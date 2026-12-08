"""Inspect and test-sign an owned release APK. Never publish or use release keys."""
from pathlib import Path
import argparse,hashlib,json,os,re,secrets,shutil,subprocess,zipfile
from .common import ROOT,owned_output,clean_environment,sha256,write_json,run

def attributes(text,name):
    namespace=r'(?:(?:android|http://schemas\.android\.com/apk/res/android):)?'
    return re.findall(r'^\s*A:\s*'+namespace+re.escape(name)+r'(?:\([^)]*\))?\s*=\s*([^\r\n]*)',text,re.M)

def false_field(text,name):
    values=attributes(text,name)
    return bool(values) and all(re.match(r'^(?:false|(?:\(type\s+0x12\)\s*)?0x0+)(?:\s|$)',value) for value in values)

def validate_network_security(network):
    elements=re.findall(r'^\s*E:\s*([\w-]+)',network,re.M)
    sources=attributes(network,'src')
    if not elements or elements[0]!='network-security-config' or elements.count('base-config')!=1:
        raise ValueError('Expected the reviewed single-base release network policy.')
    if set(elements)-{'network-security-config','base-config','trust-anchors','certificates'}:
        raise ValueError('Unreviewed release network override.')
    if not false_field(network,'cleartextTrafficPermitted'):
        raise ValueError('Every release cleartext policy must explicitly deny traffic.')
    if not sources or len(sources)!=elements.count('certificates') or any(not re.match(r'^"system"(?:\s|$)',src) for src in sources):
        raise ValueError('Release trusts only system certificate authorities.')

def apk_payload(path):
    # APK v2/v3 signing changes the signing block, not uncompressed payloads.
    result={}
    with zipfile.ZipFile(path) as apk:
        for entry in apk.infolist():
            if entry.is_dir() or re.fullmatch(r'META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))',entry.filename,re.I):continue
            if entry.filename in result:raise ValueError('Duplicate APK entry.')
            with apk.open(entry) as content:
                result[entry.filename]=hashlib.file_digest(content,'sha256').hexdigest()
    return result

def signature_fingerprint(text):
    matches=re.findall(r'^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$',text,re.M)
    if len(matches)!=1:raise ValueError('Expected exactly one verified test signing certificate.')
    return matches[0].lower()

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--apk',required=True);p.add_argument('--workspace',required=True)
    p.add_argument('--existing-apk',action='store_true',help='Inspect and directly test-sign an existing APK without Gradle; does not qualify the complete artifact gate.')
    args=p.parse_args();out=owned_output(args.out);apk=Path(args.apk).resolve();work=Path(args.workspace).resolve()
    if ROOT/'build' not in apk.parents or work.name!='android-workspace' or work.parent.parent!=ROOT/'build' or not work.parent.name.startswith('phase7-'):
        raise ValueError('Use a task-owned APK and Phase 7 Android workspace.')
    from .android import java_identity
    java_identity()
    sdk=Path(os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT') or Path(os.environ['LOCALAPPDATA'])/'Android/Sdk')
    tools=sdk/'build-tools/35.0.0';aapt=tools/'aapt2.exe';env=clean_environment()
    def dump(*args):
        result=subprocess.run([aapt,*args,apk],capture_output=True,check=True,env=env)
        return result.stdout.decode('utf8',errors='replace')
    badging=dump('dump','badging');manifest=dump('dump','xmltree','--file','AndroidManifest.xml');resources=dump('dump','resources')
    package=re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'",badging,re.M)
    assert package and package.group(1)=='com.vedamrit' and 'application-debuggable' not in badging
    assert false_field(manifest,'usesCleartextTraffic') and false_field(manifest,'allowBackup')
    resource=re.search(r'xml/network_security_config\s+\(\) \(file\) (\S+) type=XML',resources);assert resource
    network=dump('dump','xmltree','--file',resource.group(1))
    validate_network_security(network)
    assert 'xml/debug_network_security_config' not in resources
    permissions=re.findall(r"uses-permission(?:-[^:]*)?: name='([^']+)'",badging)
    # ACCESS_WIFI_STATE is a normal permission merged by pinned MapLibre 13.7.1.
    permitted={'android.permission.INTERNET','android.permission.ACCESS_NETWORK_STATE','android.permission.ACCESS_WIFI_STATE','android.permission.ACCESS_FINE_LOCATION',
        'android.permission.ACCESS_COARSE_LOCATION','android.permission.CAMERA','android.permission.RECORD_AUDIO','android.permission.WRITE_EXTERNAL_STORAGE',
        'android.permission.READ_EXTERNAL_STORAGE','com.vedamrit.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION'}
    assert set(permissions)<=permitted,'Unexpected merged release permissions require review.'
    for legacy in ('WRITE_EXTERNAL_STORAGE','READ_EXTERNAL_STORAGE'):
        assert re.search(r"uses-permission: name='android.permission\."+legacy+r"' maxSdkVersion='28'",badging)
    (out/'release-manifest.txt').write_text(manifest);(out/'release-network.txt').write_text(network)
    if not args.existing_apk:
        assert sha256(apk)==sha256(work/'app/build/outputs/apk/release/app-release-unsigned.apk'),'The APK must match this workspace build.'
        config=(work/'app/build/generated/source/buildConfig/release/com/example/vedaahar/BuildConfig.java').read_text()
        for name,value in [('DEBUG','false'),('DEBUG_API_CONNECT_HOST','""'),('BOOKING_ISOLATION_MARKER','""'),('AGENTIC_DRAFT_PREVIEW','false'),('LOCAL_HOSPITAL_PHOTO_PREVIEW','false'),('MAPTILER_API_KEY','""')]:
            assert re.search(r'\b'+name+r'\s*=\s*'+re.escape(value)+r';',config),name
        from .android import gradle
        assert gradle(work,out,[':app:validateReleaseApiBaseUrl','-PproductionRelease=true'],tag='production-missing-signer')!=0
        assert 'Production release requires external signing material.' in (out/'production-missing-signer.log').read_text(errors='replace')
    unsigned_payload=apk_payload(apk)
    stringfile=out/'apk-strings.private.txt';key=out/'validation-signing.private.p12'
    try:
        with zipfile.ZipFile(apk) as bundle,stringfile.open('wb') as output:
            assert not any('booking-isolation.json' in name for name in bundle.namelist())
            dexfiles=[name for name in bundle.namelist() if re.fullmatch(r'classes\d*\.dex',name)]
            origin=False;keystore=False
            for name in dexfiles:
                data=bundle.read(name);origin|=b'https://release.vedamrit.test/' in data;keystore|=b'AndroidKeyStore' in data
                assert not any(debug in data for debug in (b'http://10.0.2.2:8000',b'http://127.0.0.1:8000',b'http://localhost:8000')),'Debug API origin embedded in release DEX.'
                for value in re.findall(rb'[\x20-\x7e]{16,}',data):output.write(value+b'\n')
            assert origin and keystore
        from .scan import gitleaks
        scanner=json.loads((ROOT/'release/scanner-tools.json').read_text())['gitleaks'];exe=out/'gitleaks.exe'
        if not exe.exists():
            import urllib.request,io,hashlib
            with urllib.request.urlopen(scanner['url'],timeout=60) as response:binary=response.read()
            assert hashlib.sha256(binary).hexdigest()==scanner['archive_sha256']
            with zipfile.ZipFile(io.BytesIO(binary)) as bundle:exe.write_bytes(bundle.read('gitleaks.exe'))
        assert sha256(exe)==scanner['executable_sha256']
        # Scan only the extracted APK strings, never local signing material.
        staging=out/'apk-scan';staging.mkdir();temporary=staging/'strings.txt';stringfile.replace(temporary)
        try:scan=run([exe,'dir',staging,'--redact=100','--no-banner','--report-format','json','--report-path',out/'apk-secrets-redacted.json'],out/'apk-secret-scan.log')
        finally:temporary.unlink(missing_ok=True)
        assert scan==0,'Release APK secret scan failed.'
        password=secrets.token_urlsafe(32);env['VEDAMRIT_TEST_SIGNING_PASSWORD']=password
        # Small standalone signing tools need no build daemon or large heap.
        env['JAVA_TOOL_OPTIONS']='-Xmx128m -XX:+UseSerialGC'
        keytool=Path(os.environ['JAVA_HOME'])/'bin/keytool.exe'
        signer=[Path(os.environ['JAVA_HOME'])/'bin/java.exe','-Xmx128m','-jar',tools/'lib/apksigner.jar']
        assert run([keytool,'-genkeypair','-alias','validation','-keystore',key,'-storetype','PKCS12','-keyalg','RSA','-keysize','2048',
            '-dname','CN=VedAmrit Phase7 Validation Only','-validity','30','-storepass:env','VEDAMRIT_TEST_SIGNING_PASSWORD'],out/'test-key-generation.log',env=env)==0
        certificate=out/'validation-signing-certificate.der'
        assert run([keytool,'-exportcert','-alias','validation','-keystore',key,'-storepass:env','VEDAMRIT_TEST_SIGNING_PASSWORD',
            '-file',certificate],out/'test-certificate-export.log',env=env)==0
        certificate_sha256=sha256(certificate)
        signed=out/'release-validation-test-signed.apk'
        signing={
            'VEDAMRIT_SIGNING_STORE':str(key),'VEDAMRIT_SIGNING_STORE_PASSWORD':password,
            'VEDAMRIT_SIGNING_ALIAS':'validation','VEDAMRIT_SIGNING_KEY_PASSWORD':password}
        if args.existing_apk:
            assert run([*signer,'sign','--ks',key,'--ks-key-alias','validation',
                '--ks-pass','env:VEDAMRIT_TEST_SIGNING_PASSWORD','--key-pass','env:VEDAMRIT_TEST_SIGNING_PASSWORD',
                '--out',signed,apk],out/'direct-test-signing.log',env=env)==0
        else:
            assert gradle(work,out,[':app:validateReleaseApiBaseUrl','-PproductionRelease=true'],tag='production-test-origin',test_signing=signing)!=0
            assert 'Production release requires an approved real API origin.' in (out/'production-test-origin.log').read_text(errors='replace')
            assert gradle(work,out,[':app:assembleRelease'],tag='test-gradle-signing',test_signing=signing)==0
            shutil.copy2(work/'app/build/outputs/apk/release/app-release.apk',signed)
        assert run([*signer,'verify','--verbose','--print-certs',signed],out/'test-signature-verification.log',env=env)==0
        assert signature_fingerprint((out/'test-signature-verification.log').read_text())==certificate_sha256,'Unexpected signing identity.'
        assert apk_payload(signed)==unsigned_payload,'Signed artifact payload differs from the inspected APK.'
        write_json(out/('release-artifact-inspection.json' if args.existing_apk else 'release-artifact.json'),{'non_debuggable':True,'cleartext_denied':True,'system_ca_only':True,'backup_disabled':True,
            'keystore_code_present':True,'debug_configuration_absent':None if args.existing_apk else True,'known_debug_origins_absent':True,
            'production_missing_signer_rejected':None if args.existing_apk else True,'production_test_origin_rejected':None if args.existing_apk else True,'permissions':permissions,'legacy_storage_max_sdk':28,'apk_secret_scan_exit':scan,
            'unsigned_sha256':sha256(apk),'test_signed_sha256':sha256(signed),'signature_verified':True,
            'application_id':package.group(1),'version_code':int(package.group(2)),'version_name':package.group(3),
            'certificate_sha256':certificate_sha256,'signed_payload_matches_inspected':True,
            'gradle_external_signing_verified':not args.existing_apk,'complete_artifact_gate':not args.existing_apk,
            'production_signed':False,'published':False,'device_installed':False})
        return 0
    finally:stringfile.unlink(missing_ok=True);key.unlink(missing_ok=True)

if __name__=='__main__':raise SystemExit(main())
