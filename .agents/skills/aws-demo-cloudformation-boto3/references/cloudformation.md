# Plantilla CloudFormation de la demo — referencia

Fragmentos orientativos para T50. Verificá nombres de propiedades y el parámetro SSM de la AMI contra la documentación vigente al implementar.

## Contenido

1. Parámetros
2. Security group
3. Rol e instance profile
4. Instancia
5. Elastic IP
6. Tests estructurales

## 1. Parámetros

```yaml
Parameters:
  DemoTag:            { Type: String, AllowedPattern: "^v\\d+\\.\\d+\\.\\d+.*$" }
  ApiImageDigest:     { Type: String, AllowedPattern: "^ghcr\\.io/.+@sha256:[a-f0-9]{64}$" }
  WebImageDigest:     { Type: String, AllowedPattern: "^ghcr\\.io/.+@sha256:[a-f0-9]{64}$" }
  ParameterPrefix:    { Type: String, Default: "/vaaet-demo" }
  ExpiresOn:          { Type: String, AllowedPattern: "^\\d{4}-\\d{2}-\\d{2}$" }
  LatestAmiId:
    Type: AWS::SSM::Parameter::Value<AWS::EC2::Image::Id>
    Default: /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64
```

El `AllowedPattern` de los digests hace que un tag mutable falle en el deploy, no en la demo.

## 2. Security group

```yaml
  DemoSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: VAAET demo - solo HTTPS y ACME
      SecurityGroupIngress:
        - { IpProtocol: tcp, FromPort: 443, ToPort: 443, CidrIp: 0.0.0.0/0 }
        - { IpProtocol: tcp, FromPort: 80,  ToPort: 80,  CidrIp: 0.0.0.0/0 }   # ACME HTTP-01 y redirección
      SecurityGroupEgress:
        - { IpProtocol: tcp, FromPort: 443, ToPort: 443, CidrIp: 0.0.0.0/0 }
      Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]
```

Sin `VpcId` usa la VPC por defecto. Si la instalación de paquetes de Amazon Linux necesitara salida por 80, agregalo con comentario; no abras `-1` (todos los protocolos).

## 3. Rol e instance profile

```yaml
  InstanceRole:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - { Effect: Allow, Principal: { Service: ec2.amazonaws.com }, Action: sts:AssumeRole }
      ManagedPolicyArns:
        - arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
      Policies:
        - PolicyName: read-demo-parameters
          PolicyDocument:
            Version: "2012-10-17"
            Statement:
              - Effect: Allow
                Action: [ssm:GetParameter, ssm:GetParameters, ssm:GetParametersByPath]
                Resource: !Sub "arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:parameter${ParameterPrefix}/*"
      Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]

  InstanceProfile:
    Type: AWS::IAM::InstanceProfile
    Properties: { Roles: [ !Ref InstanceRole ] }
```

`SecureString` con la clave administrada `aws/ssm`: confirmá en el ensayo si el rol necesita `kms:Decrypt` explícito (con la clave administrada por AWS normalmente no; con una CMK propia sí, acotado a esa clave). Sin nombre fijo de rol alcanza con `CAPABILITY_IAM` (con `RoleName` haría falta `CAPABILITY_NAMED_IAM`); el comando `deploy` de `infra/aws/` debe pasarla.

## 4. Instancia

IMDSv2 con límite de saltos 1 se declara en un `AWS::EC2::LaunchTemplate` (`LaunchTemplateData.MetadataOptions`), que es donde CloudFormation documenta esa propiedad; la instancia referencia el template. No pongas `MetadataOptions` directo en `AWS::EC2::Instance` sin confirmar con `cfn-lint` que la versión vigente del esquema lo acepta.

```yaml
  DemoLaunchTemplate:
    Type: AWS::EC2::LaunchTemplate
    Properties:
      LaunchTemplateData:
        InstanceType: m7i-flex.large
        ImageId: !Ref LatestAmiId
        IamInstanceProfile: { Arn: !GetAtt InstanceProfile.Arn }
        SecurityGroupIds: [ !GetAtt DemoSecurityGroup.GroupId ]
        MetadataOptions: { HttpTokens: required, HttpPutResponseHopLimit: 1, HttpEndpoint: enabled }
        BlockDeviceMappings:
          - DeviceName: /dev/xvda
            Ebs: { VolumeType: gp3, VolumeSize: 30, Encrypted: true, DeleteOnTermination: true }
        TagSpecifications:
          - ResourceType: instance
            Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]
          - ResourceType: volume
            Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]
        UserData:
          Fn::Base64: !Sub |
            #!/bin/bash
            set -euo pipefail
            # Sin secretos: los valores se leen de ${ParameterPrefix} en runtime y nunca se imprimen.
            # ... instalar Docker, leer parámetros, docker pull ${ApiImageDigest} ${WebImageDigest},
            # ... docker compose --profile demo up -d
      TagSpecifications:
        - ResourceType: launch-template
          Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]

  DemoInstance:
    Type: AWS::EC2::Instance
    Properties:
      LaunchTemplate:
        LaunchTemplateId: !Ref DemoLaunchTemplate
        Version: !GetAtt DemoLaunchTemplate.LatestVersionNumber
```

El egress sólo 443 puede no alcanzar para instalar paquetes o Docker desde el `user-data`: validalo en el ensayo (T54) y, si hace falta 80 u otro destino, agregalo en la plantilla con comentario y test.

## 5. Elastic IP

```yaml
  DemoEip:
    Type: AWS::EC2::EIP
    Properties:
      Domain: vpc
      InstanceId: !Ref DemoInstance
      Tags: [ { Key: project, Value: vaaet-demo }, { Key: expires-on, Value: !Ref ExpiresOn } ]

Outputs:
  PublicHost:
    Value: !Sub "${DemoEip.PublicIp}.sslip.io"   # verificá el formato aceptado por sslip.io (puntos o guiones)
```

No exportes outputs (`Export`) ni incluyas el ID de cuenta en ellos.

## 6. Tests estructurales

CloudFormation usa tags YAML (`!Ref`, `!Sub`) que `yaml.safe_load` rechaza. Un loader mínimo (PyYAML ya viene con cfn-lint):

```python
import pathlib, re
import yaml

class _CfnLoader(yaml.SafeLoader):
    pass

def _tag(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {f"Fn::{suffix}" if suffix != "Ref" else "Ref": value}

_CfnLoader.add_multi_constructor("!", _tag)
TEMPLATE = yaml.load(pathlib.Path("infra/aws/template.yaml").read_text(), Loader=_CfnLoader)
RESOURCES = TEMPLATE["Resources"]

def _of_type(kind):
    return {k: v for k, v in RESOURCES.items() if v["Type"] == kind}

def test_no_ssh_port():
    for sg in _of_type("AWS::EC2::SecurityGroup").values():
        for rule in sg["Properties"].get("SecurityGroupIngress", []):
            assert not (rule["FromPort"] <= 22 <= rule["ToPort"])

def _launch_data():
    templates = _of_type("AWS::EC2::LaunchTemplate").values()
    assert templates, "la instancia debe lanzarse desde un LaunchTemplate"
    return [lt["Properties"]["LaunchTemplateData"] for lt in templates]

def test_instance_uses_launch_template():
    for inst in _of_type("AWS::EC2::Instance").values():
        assert "LaunchTemplate" in inst["Properties"]
        assert "MetadataOptions" not in inst["Properties"]   # una sola fuente de verdad

def test_imdsv2_hop_limit_one():
    for data in _launch_data():
        md = data["MetadataOptions"]
        assert md["HttpTokens"] == "required" and md["HttpPutResponseHopLimit"] == 1

def test_volume_encrypted():
    for data in _launch_data():
        for bdm in data["BlockDeviceMappings"]:
            assert bdm["Ebs"]["Encrypted"] is True

def test_user_data_has_no_secrets():
    text = pathlib.Path("infra/aws/template.yaml").read_text()
    assert not re.search(r"(?i)(password|secret|token|postgres(ql)?://)\s*[:=]\s*\S", text)

def test_every_taggable_resource_has_project_tag():
    taggable = {"AWS::EC2::SecurityGroup", "AWS::EC2::EIP", "AWS::IAM::Role"}
    for name, res in RESOURCES.items():
        if res["Type"] in taggable:
            keys = {t["Key"] for t in res["Properties"].get("Tags", [])}
            assert {"project", "expires-on"} <= keys, name
    for data in _launch_data():   # instancia y volumen se etiquetan vía TagSpecifications
        kinds = {spec["ResourceType"] for spec in data["TagSpecifications"]}
        assert {"instance", "volume"} <= kinds
```

Ajustá la regex de secretos para no producir falsos positivos con nombres de parámetros (p. ej. `DB_PASSWORD_PARAM`), y agregá un test que verifique que el `Resource` de la política del rol contiene el prefijo y nunca `*`.
