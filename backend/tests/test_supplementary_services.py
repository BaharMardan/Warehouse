from decimal import Decimal as D
import pytest
from pydantic import ValidationError
from app.services.remaining_invoice import RemainingBatchInput,calculate,calculate_many
from app.services.income_report import classify_row
from tests.test_remaining_demand import request,context


@pytest.mark.parametrize('name,description',[(None,'خدمات تکمیلی و غیر متعارف'),('', 'خدمات تکمیلی و غیر متعارف'),
    ('  جابه‌جایی  ','خدمات تکمیلی و غیر متعارف (جابه‌جایی)')])
def test_manual_service_uses_exact_amount_and_optional_parenthesized_name(name,description):
    payload=request(supplementary_services=[{'name':name,'amount':1500}])
    result=calculate(payload=payload,**context())
    baseline=calculate(payload=request(),**context())
    row=next(r for r in result['rows'] if r['kind']=='service')
    assert row['description']==description
    assert row['quantity'] is None
    assert D(row['price'])==1500
    assert D(result['total'])-D(baseline['total'])==1650
    assert classify_row(row['kind'],row['description'])=='other_service'
    assert result['snapshot']['supplementary_services'][0]['amount']=='1500'


def test_batch_does_not_repeat_manual_service_for_each_goods_row():
    c=context();source=c.pop('source');tariff=c.pop('tariff')
    payload=RemainingBatchInput(rows=[{'source_id':i,'hscode':'123','kala_code':'101','amount':1000} for i in [1,2]],
        days=3,insurance_percent=0,supplementary_services=[{'amount':1200,'name':'test'}])
    result=calculate_many(payload=payload,sources=[source,{**source,'id':2}],tariffs=[tariff,tariff],**c)
    services=[r for r in result['rows'] if r['kind']=='service']
    assert len(services)==1 and D(services[0]['price'])==1200


@pytest.mark.parametrize('amount',[-1,'1.5','NaN','Infinity',None])
def test_invalid_rial_amount_is_rejected(amount):
    with pytest.raises(ValidationError):request(supplementary_services=[{'amount':amount}])


def test_amount_is_required_but_name_is_optional():
    with pytest.raises(ValidationError):request(supplementary_services=[{}])
    assert request(supplementary_services=[{'amount':0}]).supplementary_services[0].name is None


def test_amount_and_name_are_part_of_preview_hash():
    first=calculate(payload=request(supplementary_services=[{'amount':1500,'name':'a'}]),**context())
    for item in [{'amount':1600,'name':'a'},{'amount':1500,'name':'b'}]:
        assert calculate(payload=request(supplementary_services=[item]),**context())['preview_hash']!=first['preview_hash']
