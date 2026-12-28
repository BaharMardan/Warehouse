from decimal import Decimal
import pytest
from pydantic import ValidationError
from app.crud.registry import TaliKalaOtherServiceInput
from app.services.receipt_invoice import service_charges
from app.services.income_report import classify_row


@pytest.mark.parametrize('amount',[-1,'1.5','NaN','Infinity'])
def test_invalid_manual_amount_is_rejected(amount):
    with pytest.raises(ValidationError):TaliKalaOtherServiceInput(tali_id=1,custom_amount=amount)


def test_custom_service_has_no_catalog_link():
    with pytest.raises(ValidationError):
        TaliKalaOtherServiceInput(tali_id=1,kala_other_service_id=2,custom_amount=100)


def test_optional_name_and_zero_amount_are_valid():
    item=TaliKalaOtherServiceInput(tali_id=1,custom_amount=0)
    assert item.custom_amount==0 and item.custom_name is None


@pytest.mark.parametrize('name,expected',[(None,'خدمات تکمیلی و غیر متعارف'),(' test ','خدمات تکمیلی و غیر متعارف (test)')])
def test_snapshot_charges_manual_price_once_and_preserves_normal_services(name,expected):
    charges=service_charges(other=[{'title':name,'price':'1500','is_supplementary':1,'number_service':99},
        {'title':'catalog','price':'100','number_service':3}],
        strip=[],night=[],diamound=[],vehicle=[],container_weights={},excess_catalog={},
        freight_rate=0,carrier_count=0)
    assert charges[0].description==expected
    assert charges[0].price==Decimal(1500) and charges[0].quantity is None
    assert charges[1].price==Decimal(300)
    assert classify_row('service',charges[0].description)=='other_service'
