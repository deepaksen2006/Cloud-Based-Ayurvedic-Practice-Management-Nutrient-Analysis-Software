"""Test-only PKCS12 fixtures. Never install the private root on any device/host."""
from pathlib import Path
import argparse,json,os,secrets,subprocess
from .common import owned_output,clean_environment
parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);args=parser.parse_args()
OUT=owned_output(args.out);TLS=OUT/'tls';TLS.mkdir(exist_ok=False)
KEYTOOL=Path(os.environ['JAVA_HOME'])/'bin/keytool.exe'
password=secrets.token_urlsafe(28);env=clean_environment();env['VEDAMRIT_TLS_FIXTURE_PASSWORD']=password
def run(*args):
    with (OUT/'tls-generation.log').open('ab') as log:
        code=subprocess.run([str(KEYTOOL),*map(str,args),'-storepass:env','VEDAMRIT_TLS_FIXTURE_PASSWORD'],
            env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode
    assert code==0,'Test certificate generation failed'
def generate(name,dn):
    run('-genkeypair','-alias','server','-keystore',TLS/(name+'.p12'),'-storetype','PKCS12','-keyalg','RSA','-keysize','2048',
        '-dname',dn,'-validity','3650','-ext','bc:c' if name=='root' else 'bc=ca:false','-startdate','-30d')
generate('root','CN=VedAmrit Isolated Test Root')
run('-exportcert','-alias','server','-keystore',TLS/'root.p12','-rfc','-file',TLS/'root.pem')
run('-importcert','-noprompt','-alias','test-root','-keystore',TLS/'trust.p12','-storetype','PKCS12','-file',TLS/'root.pem')
for name in ['valid','mismatch','expired']:
    generate(name,'CN=Isolated Test Endpoint')
    run('-certreq','-alias','server','-keystore',TLS/(name+'.p12'),'-file',TLS/(name+'.csr'))
    sans='dns:wrong.example.invalid' if name=='mismatch' else 'dns:localhost,ip:127.0.0.1,dns:release.vedamrit.test'
    run('-gencert','-alias','server','-keystore',TLS/'root.p12','-infile',TLS/(name+'.csr'),'-outfile',TLS/(name+'.pem'),'-rfc',
        '-startdate','-20d' if name=='expired' else '-1d','-validity','1' if name=='expired' else '365',
        '-ext','SAN='+sans,'-ext','KU=digitalSignature,keyEncipherment','-ext','EKU=serverAuth')
    run('-importcert','-noprompt','-alias','test-root','-keystore',TLS/(name+'.p12'),'-file',TLS/'root.pem')
    run('-importcert','-alias','server','-keystore',TLS/(name+'.p12'),'-file',TLS/(name+'.pem'))
generate('untrusted','CN=Untrusted Isolated Test Endpoint')
(TLS/'fixture.private.json').write_text(json.dumps({'password':password}),encoding='utf8')
