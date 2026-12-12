from decimal import Decimal as D
import pytest
from pydantic import ValidationError
from app.services.remaining_invoice import RemainingInput, RemainingBatchInput, calculate, calculate_many
from app.services.income_report import classify_row


def request(**changes):
    return RemainingInput(**{'days':3,'source_id':1,'hscode':'123','kala_code':'101',
        'amount':1000,'insurance_percent':0,**changes})


def context():
    return {'source':{'id':1,'description':'goods','zarib_mahal':'مسقف'},
        'tariff':{'kala_code':'101','storage_price':100},'cargo':'weight',
        'settings':{'system_service_rate':100,'tax_rate':10},'original_id':30,
        'original_insurance':0,'receipt_id':7,'tally_id':10,
        'demand_catalog':[{'id':1,'title':'demand','price_gher_edari':'100','price_holiday':'200'}]}


def test_demand_is_optional_and_absent_by_default():
    result=calculate(payload=request(),**context())
    assert not any(r['kind']=='service' for r in result['rows'])


@pytest.mark.parametrize('pricing,price',[('off_hours',250),('holiday',500)])
def test_selected_demand_is_priced_taxed_and_reported(pricing,price):
    payload=request(demand_services=[{'service_id':1,'quantity':'2.5','pricing_type':pricing}])
    result=calculate(payload=payload,**context())
    baseline=calculate(payload=request(),**context())
    row=next(r for r in result['rows'] if r['kind']=='service')
    assert D(row['price'])==price
    assert classify_row(row['kind'],row['description'])=='demurrage'
    assert D(result['subtotal'])-D(baseline['subtotal'])==price
    assert D(result['tax'])-D(baseline['tax'])==D(price)/10
    assert result['snapshot']['demand_services'][0]['pricing_type']==pricing


def test_multiple_goods_do_not_duplicate_demand():
    c=context();source=c.pop('source');tariff=c.pop('tariff')
    payload=RemainingBatchInput(rows=[{'source_id':i,'hscode':'123','kala_code':'101','amount':1000} for i in [1,2]],
        days=3,insurance_percent=0,demand_services=[{'service_id':1,'quantity':2,'pricing_type':'holiday'}])
    result=calculate_many(payload=payload,sources=[source,{**source,'id':2}],tariffs=[tariff,tariff],**c)
    services=[r for r in result['rows'] if r['kind']=='service']
    assert len(services)==1 and D(services[0]['price'])==400


@pytest.mark.parametrize('rate',[None,'bad','-1','NaN'])
def test_invalid_demand_rate_is_rejected(rate):
    c=context();c['demand_catalog'][0]['price_gher_edari']=rate
    with pytest.raises(ValueError):calculate(payload=request(demand_services=[{'service_id':1,'quantity':1}]),**c)


def test_tariff_change_invalidates_preview_hash():
    payload=request(demand_services=[{'service_id':1,'quantity':1}])
    c=context();first=calculate(payload=payload,**c)
    c['demand_catalog'][0]['price_gher_edari']='200'
    assert first['preview_hash']!=calculate(payload=payload,**c)['preview_hash']


@pytest.mark.parametrize('quantity',[0,-1,'NaN'])
def test_demand_quantity_must_be_positive(quantity):
    with pytest.raises(ValidationError):request(demand_services=[{'service_id':1,'quantity':quantity}])
