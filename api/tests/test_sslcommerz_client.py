"""BE-06 SSLCommerz client (mocked transport; no network)."""
import hashlib
import io
import logging

import pytest

from app.core import config
from app.core.config import GatewayConfig
from app.integrations import sslcommerz as gw
from conftest import FakeGateway


def test_money_conversion():
    assert gw.poisha_to_str(200000) == "2000.00"
    assert gw.poisha_to_str(5) == "0.05"
    assert gw.str_to_poisha("2000.00") == 200000
    assert gw.str_to_poisha("1999.99") == 199999
    assert gw.str_to_poisha("2000") == 200000
    with pytest.raises(TypeError):
        gw.poisha_to_str(2000.0)
    with pytest.raises(TypeError):
        gw.str_to_poisha(2000.0)
    with pytest.raises(ValueError):
        gw.str_to_poisha("12.345")


def test_map_method():
    assert gw.map_method("BKash") == "bkash"
    assert gw.map_method("NAGAD-Nagad") == "nagad"
    assert gw.map_method("DBBL Mobile Banking") == "rocket"
    assert gw.map_method("VISA-Dutch Bangla", "VISA") == "card"
    assert gw.map_method("IBBL", "IB") == "internet_banking"
    assert gw.map_method("Something new") == "other"


def _signed(form: dict, password: str) -> dict:
    names = sorted(form)
    data = {**form, "store_passwd": hashlib.md5(password.encode()).hexdigest()}
    joined = "&".join(f"{k}={data[k]}" for k in sorted(data))
    return {**form, "verify_key": ",".join(names), "verify_sign": hashlib.md5(joined.encode()).hexdigest()}


def test_verify_sign():
    form = _signed({"amount": "2000.00", "tran_id": "DCABX", "val_id": "V1", "status": "VALID"}, "secret-pass")
    assert gw.verify_sign(form, "secret-pass") is True
    assert gw.verify_sign({**form, "amount": "20.00"}, "secret-pass") is False
    assert gw.verify_sign({k: v for k, v in form.items() if k != "verify_sign"}, "secret-pass") is False


def test_init_session_never_logs_the_password(gateway, caplog):
    cfg = GatewayConfig(FakeGateway.STORE_ID, FakeGateway.STORE_PASSWORD, sandbox=True)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    logging.getLogger().addHandler(handler)
    caplog.set_level(logging.DEBUG)
    try:
        url = gw.init_session(cfg, tran_id="DCABTEST0000000000000001", amount_poisha=200000, product_name="Fee",
                              product_category="Membership", customer={"name": "A B", "email": "a@test.invalid"},
                              urls={k: f"https://api.dcaban.org/v1/payments/sslcommerz/{k}"
                                    for k in ("success", "fail", "cancel", "ipn")}, value_a="x")
    finally:
        logging.getLogger().removeHandler(handler)
    assert url.startswith("https://sandbox.sslcommerz.com/")
    sent = gateway.requests[0].content.decode()
    assert "total_amount=2000.00" in sent and "currency=BDT" in sent and "cus_postcode=" in sent
    assert FakeGateway.STORE_PASSWORD not in stream.getvalue() and FakeGateway.STORE_PASSWORD not in caplog.text
    assert "dcab-test-store-pass" not in repr(cfg)


def test_gateway_failed_answer_raises(gateway):
    gateway.session = {"status": "FAILED", "failedreason": "Store Credential Error Or Store is De-active"}
    cfg = GatewayConfig(FakeGateway.STORE_ID, FakeGateway.STORE_PASSWORD, sandbox=True)
    with pytest.raises(gw.GatewayError) as e:
        gw.init_session(cfg, tran_id="DCABTEST0000000000000002", amount_poisha=100, product_name="x",
                        product_category="Membership", customer={"name": "A", "email": "a@test.invalid"},
                        urls={k: "https://x" for k in ("success", "fail", "cancel", "ipn")}, value_a="x")
    assert FakeGateway.STORE_PASSWORD not in str(e.value)


def test_staging_cannot_use_live(monkeypatch):
    monkeypatch.setenv("SSLCOMMERZ_SANDBOX", "false")
    monkeypatch.setenv("DCAB_ENV", "staging")
    with pytest.raises(RuntimeError):
        config.check_startup()
    monkeypatch.setenv("DCAB_ENV", "production")
    config.check_startup()


def test_live_mode_setting_refused_off_production(monkeypatch):
    values = {"sslcommerz.store_id": "s", "sslcommerz.store_password": "p", "sslcommerz.mode": "live"}
    monkeypatch.setattr("app.settings_admin.get_setting", lambda db, k: values.get(k))
    monkeypatch.setenv("DCAB_ENV", "staging")
    with pytest.raises(config.GatewayNotConfigured):
        config.gateway_config(None)
    values["sslcommerz.mode"] = "sandbox"
    assert config.gateway_config(None).base_url == "https://sandbox.sslcommerz.com"


def test_no_real_network_without_mock():
    cfg = GatewayConfig("s", "p", sandbox=True)
    with pytest.raises(AssertionError):
        gw.validate(cfg, "V1")  # the autouse guard transport refuses
