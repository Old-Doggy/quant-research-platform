"""Source-backed maintenance invariants; no price interpolation or metadata carry."""
import numpy as np
import pandas as pd
import pytest
from tools.closeout_market_data import merge_observations, adjusted_observations


def bars():
 return pd.DataFrame(dict(ts_code='X',trade_date=['20260507','20260508'],open=[10.,11.],high=[12.,12.],low=[9.,10.],close=[11.,12.],pre_close=[10.,11.],vol=[1.,2.],roe=[.1,.1]))


def test_merge_preserves_untouched_history_and_never_forward_fills_financials():
 old=bars();new=pd.DataFrame(dict(ts_code='X',trade_date=['20260511'],open=[12.],high=[14.],low=[11.],close=[13.],pre_close=[12.],vol=[3.]))
 result=merge_observations(old,new)
 pd.testing.assert_frame_equal(result.iloc[:2].reset_index(drop=True),old,check_dtype=False)
 assert pd.isna(result.roe.iloc[-1])
 assert result.trade_date.tolist()==['20260507','20260508','20260511']


def test_source_correction_replaces_only_supplied_fields_on_matching_dates():
 old=bars();new=pd.DataFrame(dict(ts_code=['X'],trade_date=['20260507'],low=[8.]))
 result=merge_observations(old,new)
 assert result.low.tolist()==[8.,10.]
 assert result.roe.tolist()==[.1,.1]


def test_adjusted_prices_keep_positive_sub_cent_values_and_rebase_all_history():
 raw=bars();raw.loc[0,['open','high','low','close']]=.01
 factors=pd.DataFrame(dict(trade_date=['20260507','20260508'],adj_factor=[1.,10.]))
 q=adjusted_observations(raw,factors,'qfq');h=adjusted_observations(raw,factors,'hfq')
 assert q.close.tolist()==pytest.approx([.001,12.])
 assert h.close.tolist()==pytest.approx([.01,120.])
 assert q.vol.tolist()==raw.vol.tolist()


@pytest.mark.parametrize('factors', [pd.DataFrame(dict(trade_date=['20260507'],adj_factor=[1.])),pd.DataFrame(dict(trade_date=['20260507','20260508'],adj_factor=[1.,0.]))])
def test_missing_or_invalid_adjustment_factors_block_rebuild(factors):
 with pytest.raises(ValueError,match='factor'):
  adjusted_observations(bars(),factors,'qfq')


def test_duplicate_source_keys_and_mixed_symbols_are_rejected():
 with pytest.raises(ValueError):merge_observations(bars(),pd.concat([bars(),bars()]))
 with pytest.raises(ValueError):merge_observations(bars(),bars().assign(ts_code='Y'))



def test_sub_cent_adjusted_quotes_remain_visible_in_table_and_hover():
 from portfolio_app.stock_view import build_stock_quote_table
 from portfolio_app.result_presentations import build_quote_chart
 f=pd.DataFrame(dict(symbol='X',trade_date=pd.bdate_range('2024-01-02',periods=3),open=.001,high=.002,low=.0005,close=.001,vol=100.))
 assert build_stock_quote_table(f)['收盘'].tolist()==[.001]*3
 assert '.6f' in build_quote_chart(f).data[0].hovertemplate


def test_declared_financial_features_require_usable_information_times():
 from portfolio_app.research_integrity import audit_research_input,IntegrityViolation
 f=bars();f.trade_date=pd.to_datetime(f.trade_date)
 with pytest.raises(IntegrityViolation,match='可用时点'):
  audit_research_input(f,feature_fields=['roe'])
 f['roe_available_at']=f.trade_date
 assert audit_research_input(f,feature_fields=['roe'])['status']=='DECLARED_TIMING_CHECKED'


def test_missing_quality_field_cannot_pass_even_at_zero_quality_threshold():
 from portfolio_app.strategies import generate_signal
 f=pd.DataFrame(dict(trade_date=pd.bdate_range('2024-01-02',periods=90),close=np.arange(1.,91.),roe=np.nan,pb=2.))
 f['return']=f.close.pct_change()
 result=generate_signal(f,'quality_momentum',params={'min_roe':0.})
 assert not result.signal.any()
 assert not any(e['quality_pass'] for e in result.reason_evidence)


def test_source_numeric_null_is_preserved_as_missing():
 f=bars();new=pd.DataFrame(dict(ts_code=['X'],trade_date=['20260511'],vol=[None]))
 result=merge_observations(f,new)
 assert pd.isna(result.vol.iloc[-1]) and result.vol.iloc[1]==2.
