"""Independent numerical oracles for final data acceptance."""
import math

import numpy as np
import pandas as pd
import pytest

from portfolio_app.backtest import calculate_metrics, calculate_portfolio_metrics
from portfolio_app.offline_performance import calculate_performance_metrics
from portfolio_app.single_stock_performance import build_single_stock_performance, PerformanceContractError
from portfolio_app.data import build_data_quality_report


def sample_result():
    returns = pd.Series([0., .02, -.01, .03, -.02])
    nav = (1 + returns).cumprod()
    return pd.DataFrame(dict(trade_date=pd.bdate_range('2024-01-02', periods=5),
        strategy_return=returns, daily_return=returns, return_=returns,
        equity=nav, benchmark_equity=nav, position=[0, 1, 1, 1, 0],
        active_symbols=1, drawdown=nav/nav.cummax()-1)).rename(columns={'return_':'return'})


def test_all_metrics_use_daily_arithmetic_sharpe_with_one_annualization():
    frame = sample_result()
    rets = frame.strategy_return
    expected = float(rets.mean() / rets.std(ddof=0) * math.sqrt(252))
    views = [calculate_metrics(frame), calculate_portfolio_metrics(frame),
             build_single_stock_performance(frame, transaction_cost=0)['metrics'],
             calculate_performance_metrics([{'nav':1.}, *({'nav':v} for v in frame.equity)])]
    for metrics in views:
        assert metrics['sharpe'] == pytest.approx(expected)
        assert metrics['annual_return'] == pytest.approx(frame.equity.iloc[-1]**(252/len(frame))-1)


def test_metrics_include_first_session_loss_and_flat_risk_is_unavailable():
    frame = sample_result()
    frame['strategy_return'] = [-.02, .01, 0., .01, 0.]
    frame['equity'] = (1 + frame.strategy_return).cumprod()
    assert calculate_metrics(frame)['max_drawdown'] == pytest.approx(-.02)
    frame['strategy_return'] = 0.
    frame['equity'] = 1.
    assert calculate_metrics(frame)['sharpe'] is None


@pytest.mark.parametrize('column', ['strategy_return','equity','benchmark_equity','position','return'])
def test_single_stock_contract_rejects_infinity_in_every_numeric_column(column):
    frame = sample_result()
    frame[column] = frame[column].astype(float)
    frame.loc[2, column] = np.inf
    with pytest.raises(PerformanceContractError):
        build_single_stock_performance(frame, transaction_cost=0)


def test_single_stock_contract_rejects_nav_not_matching_returns():
    frame = sample_result()
    frame['equity'] *= [1, 1.1, 1.1, 1.1, 1.1]
    frame['drawdown'] = frame.equity/frame.equity.cummax()-1
    with pytest.raises(PerformanceContractError):
        build_single_stock_performance(frame, transaction_cost=0)


def test_empty_and_negative_activity_are_not_quality_passes():
    frame = pd.DataFrame(dict(trade_date=pd.bdate_range('2024-01-02',periods=2),
        open=[10.,10.],high=[11.,11.],low=[9.,9.],close=[10.,10.],vol=[100.,100.]))
    assert build_data_quality_report(frame.iloc[:0])['status'] == '需复核'
    frame.loc[0,'vol']=-1
    assert build_data_quality_report(frame)['status'] == '需复核'


def test_selected_window_benchmark_does_not_include_prior_days_move():
    from portfolio_app.research import run_single_stock_research
    from portfolio_app.data import normalise_market_frame
    close = np.linspace(10, 30, 100)
    frame = normalise_market_frame(pd.DataFrame(dict(symbol='X',trade_date=pd.bdate_range('2024-01-02',periods=100),
        open=close,high=close+1,low=close-1,close=close)))
    result=run_single_stock_research(frame,strategy_key='trend',start_date=frame.trade_date.iloc[50])
    assert result.frame.benchmark_equity.iloc[0] == 1
    assert result.frame.benchmark_equity.iloc[-1] == pytest.approx(close[-1]/close[50])


def test_portfolio_benchmark_respects_weights_and_cash():
    from portfolio_app.research import run_portfolio_research
    from portfolio_app.data import normalise_market_frame
    frames={}
    for symbol, growth in [('A',1.),('B',.2)]:
        close=10+np.arange(100)*growth
        frames[symbol]=normalise_market_frame(pd.DataFrame(dict(symbol=symbol,
            trade_date=pd.bdate_range('2024-01-02',periods=100),open=close,high=close+1,low=close-1,close=close)))
    result=run_portfolio_research(frames,strategy_key='trend',target_weights={'A':.6,'B':.2},cash_weight=.2)
    expected=(1+frames['A'].close.pct_change().fillna(0)*.6+frames['B'].close.pct_change().fillna(0)*.2).cumprod()
    np.testing.assert_allclose(result.frame.benchmark_equity,expected)


@pytest.mark.parametrize('column,value', [('open',0.),('low',-1.),('close',float('nan')),('high',float('inf')),('vol',-1.),('vol',float('inf'))])
def test_chart_payload_rejects_bad_bars_instead_of_hiding_them(column,value):
    from portfolio_app.chart_payload import build_ohlcv_payload
    frame=pd.DataFrame(dict(trade_date=pd.bdate_range('2024-01-02',periods=3),symbol='X',
        open=10.,high=11.,low=9.,close=10.,vol=100.))
    frame.loc[1,column]=value
    with pytest.raises(ValueError):
        build_ohlcv_payload(frame,symbol='X')


def test_quote_chart_and_table_share_missing_previous_close_fallback():
    from portfolio_app.result_presentations import build_quote_chart
    from portfolio_app.stock_view import build_stock_quote_table
    frame=pd.DataFrame(dict(trade_date=pd.bdate_range('2024-01-02',periods=3),
        open=[10.,11.,12.],high=[10.,11.,12.],low=[10.,11.,12.],close=[10.,11.,12.],
        pre_close=[np.nan,np.nan,11.],vol=100.))
    chart=build_quote_chart(frame)
    np.testing.assert_allclose(chart.data[0].y[1:],[.1,12/11-1])
    assert build_stock_quote_table(frame)['涨跌幅'].tolist()==['--','+10.00%','+9.09%']
    assert chart.data[0].name=='周期涨跌幅'


@pytest.mark.parametrize('column', ['open','high','low','close'])
def test_nonpositive_ohlc_cannot_enter_research(column):
    from portfolio_app.research import run_single_stock_research
    frame=pd.DataFrame(dict(symbol='X',trade_date=pd.bdate_range('2024-01-02',periods=80),
        open=10.,high=11.,low=9.,close=10.,vol=100.))
    frame.loc[4,column]=0.
    assert build_data_quality_report(frame)['status']=='需复核'
    with pytest.raises(ValueError,match='quality'):
        run_single_stock_research(frame,strategy_key='trend')


def test_weekly_ohlcv_matches_manual_calendar_buckets():
    from portfolio_app.market_periods import aggregate_ohlcv
    f=pd.DataFrame(dict(symbol='X',trade_date=pd.to_datetime(['2024-01-04','2024-01-05','2024-01-08','2024-01-09']),
        open=[10.,11.,12.,13.],high=[12.,13.,14.,15.],low=[9.,10.,11.,12.],close=[11.,12.,13.,14.],vol=[1.,2.,3.,4.]))
    result=aggregate_ohlcv(f,'1w')
    assert result[['open','high','low','close','vol']].values.tolist()==[[10.,13.,9.,12.,3.],[12.,15.,11.,14.,7.]]
    assert result.trade_date.tolist()==[pd.Timestamp('2024-01-05'),pd.Timestamp('2024-01-09')]
    assert result.pre_close.iloc[1]==12.


def test_watch_rejects_known_bad_local_history_without_exception(tmp_path,monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    root=tmp_path/'data';(root/'daily_qfq_merged').mkdir(parents=True)
    frame=pd.DataFrame(dict(ts_code='920139.BJ',trade_date=pd.bdate_range('2024-01-02',periods=800),
        open=10.,high=11.,low=9.,close=10.,vol=100.))
    frame.loc[0,'low']=0.
    frame.to_parquet(root/'daily_qfq_merged/920139.BJ.parquet',index=False)
    monkeypatch.setenv('PORTFOLIO_MODE','local')
    monkeypatch.setenv('PORTFOLIO_DATA_ROOT',str(root))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR',str(tmp_path/'state'))
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'portfolio_app/app.py'),default_timeout=60).run()
    assert not app.exception
    assert any('行情质量检查未通过' in message.value for message in app.error)
    assert not app.get('iframe')
