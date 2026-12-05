import pytest
from app.services.stock_report import filter_rows


@pytest.mark.parametrize('query', ['4010','۴۰۱۰','٤٠١٠','بسته بندی','بسته‌بندی','بسته بندي','PACK'])
def test_same_search_matches_hs_or_description(query):
    row={'hscode':'40103600','description':'کالای بسته‌بندی PACK',
         'owner_id':1,'anbar_id':1,'location':'yard','unloaded_at':'2026-01-01'}
    assert filter_rows([row],hscode=query)==[row]


def test_description_search_keeps_other_filters_and_handles_missing_text():
    row={'hscode':None,'description':'برنج','owner_id':1,'anbar_id':1,
         'location':'yard','unloaded_at':'2026-01-01'}
    assert filter_rows([row],hscode='برنج',owner_id=2)==[]
    assert filter_rows([{**row,'description':None}],hscode='برنج')==[]
