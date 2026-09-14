import httpx
import pytest

from detector.api_client import ApiClient, DeliveryError
from detector.config import DetectorConfig


def test_api_failure_is_retryable():
    def fail(request):
        raise httpx.ConnectError("offline", request=request)

    config = DetectorConfig(_env_file=None, detector_api_key="test")
    with httpx.Client(base_url="http://test", transport=httpx.MockTransport(fail)) as http:
        client = ApiClient(config, http)
        with pytest.raises(DeliveryError) as error:
            client.send_detection({"event_id": "test"}, b"jpeg")
        assert error.value.retryable


@pytest.mark.parametrize(
    "status,retryable", [(401, False), (422, False), (429, False), (503, True)]
)
def test_http_rejection(status, retryable):
    with httpx.Client(
        base_url="http://test",
        transport=httpx.MockTransport(lambda request: httpx.Response(status)),
    ) as http:
        client = ApiClient(DetectorConfig(_env_file=None, detector_api_key="test"), http)
        with pytest.raises(DeliveryError) as error:
            client.send_detection({}, b"jpeg")
        assert error.value.retryable == retryable


def test_settings_validation():
    with httpx.Client(
        base_url="http://test",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"confidence_threshold": 1.1, "alert_cooldown_seconds": 30}
            )
        ),
    ) as http:
        client = ApiClient(DetectorConfig(_env_file=None, detector_api_key="test"), http)
        with pytest.raises(ValueError):
            client.settings()
