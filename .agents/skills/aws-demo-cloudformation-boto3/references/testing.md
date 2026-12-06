# Pruebas de los scripts con botocore Stubber

Sin red, sin credenciales reales y sin moto/LocalStack. Nombres de funciones ilustrativos: los definen T49–T52.

## Fixture que impide tocar AWS real

```python
import pytest

@pytest.fixture(autouse=True)
def _fake_aws_env(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
```

Con `Stubber` activo, una llamada no stubbeada lanza `UnStubbedResponseError` en lugar de salir a la red; aun así el fixture evita que un cliente creado fuera del stub use credenciales del desarrollador.

## preflight: identidad root rechazada

```python
import boto3
from botocore.stub import Stubber

def test_preflight_rejects_root():
    sts = boto3.client("sts", region_name="us-east-1")
    with Stubber(sts) as stub:
        stub.add_response(
            "get_caller_identity",
            {"UserId": "AIDATEST", "Account": "123456789012", "Arn": "arn:aws:iam::123456789012:root"},
        )
        result = check_identity(sts)
    assert not result.ok
    assert "123456789012" not in result.message   # nunca mostrar la cuenta
```

## preflight: tipo de instancia no elegible

```python
def test_preflight_rejects_non_free_tier_instance():
    ec2 = boto3.client("ec2", region_name="us-east-1")
    with Stubber(ec2) as stub:
        stub.add_response(
            "describe_instance_types",
            {"InstanceTypes": []},
            {"InstanceTypes": ["m7i-flex.large"],
             "Filters": [{"Name": "free-tier-eligible", "Values": ["true"]}]},
        )
        assert not check_instance_eligible(ec2).ok
```

## Stack inexistente y credenciales vencidas

```python
from botocore.exceptions import TokenRetrievalError

def test_status_reports_missing_stack():
    cfn = boto3.client("cloudformation", region_name="us-east-1")
    with Stubber(cfn) as stub:
        stub.add_client_error(
            "describe_stacks", service_error_code="ValidationError",
            service_message="Stack with id vaaet-demo does not exist",
        )
        assert status(cfn=cfn).state == "absent"

def test_expired_login_shows_actionable_message(monkeypatch):
    def boom(*_a, **_k):
        raise TokenRetrievalError(provider="login", error_msg="expired")
    monkeypatch.setattr("<paquete>.clients.make_clients", boom)
    exit_code, output = run_cli(["status"])
    assert exit_code != 0
    assert "aws login" in output and "Traceback" not in output
```

Verificá qué excepción emite realmente el proveedor de `aws login` en la versión fijada de botocore y testeá esa (puede variar entre `TokenRetrievalError`, `NoCredentialsError` o un `ClientError` con `ExpiredToken`).

## deploy sin gates

```python
def test_deploy_refuses_without_public_tag(tmp_path):
    result = deploy(tag="v9.9.9", tag_exists=lambda t: False, agpl_ok=lambda: True, cfn=None)
    assert not result.ok and "tag" in result.message

def test_deploy_refuses_when_agpl_checklist_fails():
    result = deploy(tag="v1.0.0", tag_exists=lambda t: True, agpl_ok=lambda: False, cfn=None)
    assert not result.ok
```

Inyectar los gates como funciones mantiene el test sin Git ni red.

## verify-teardown: remanente detectado y cierre limpio

```python
def test_verify_teardown_detects_leftover_eip():
    tagging = boto3.client("resourcegroupstaggingapi", region_name="us-east-1")
    ec2 = boto3.client("ec2", region_name="us-east-1")
    with Stubber(tagging) as ts, Stubber(ec2) as es:
        ts.add_response("get_resources", {"ResourceTagMappingList": []})
        es.add_response("describe_addresses", {"Addresses": [{"AllocationId": "eipalloc-1", "PublicIp": "203.0.113.10",
                                                              "Tags": [{"Key": "project", "Value": "vaaet-demo"}]}]})
        # ... respuestas vacías para instancias, volúmenes, parámetros, log groups y otras regiones
        report = verify_teardown(tagging=tagging, ec2=ec2, ...)
    assert not report.clean
    assert "Elastic IP" in report.summary
```

Para los paginadores, `Stubber` responde página por página: encadená varias `add_response` con `NextToken` para probar que el barrido no se queda en la primera.
