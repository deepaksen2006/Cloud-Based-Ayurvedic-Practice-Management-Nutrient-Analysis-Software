"""Focused release-harness tests; no application DB, model, Gradle or device."""
from pathlib import Path
import json,os,subprocess,sys,tempfile,unittest,zipfile
from unittest.mock import patch
from . import android,artifact,provision
from .common import ROOT,clean_environment

NETWORK='''E: network-security-config (line=2)
  E: base-config (line=3)
    A: cleartextTrafficPermitted=false
    E: trust-anchors (line=4)
      E: certificates (line=5)
        A: src="system" (Raw: "system")
'''

class ReleaseHarnessSecurityTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.out=Path(self.directory.name)
    def test_optimized_python_cannot_disable_release_checks(self):
        result=subprocess.run([sys.executable,'-B','-O','-c','import scripts.release.common'],cwd=ROOT,
            env=clean_environment(),capture_output=True,text=True,timeout=15)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('refuses optimized Python',result.stderr)
    def test_untrusted_environment_cannot_inject_tls_or_java_options(self):
        with patch.dict(os.environ,{'JAVA_TOOL_OPTIONS':'untrusted','_JAVA_OPTIONS':'untrusted',
            'UV_INSECURE_HOST':'example.invalid','SSL_CERT_FILE':'untrusted','JWT_SIGNING_KEY':'synthetic'}):
            env=clean_environment()
        self.assertFalse({'JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','UV_INSECURE_HOST','SSL_CERT_FILE','JWT_SIGNING_KEY'} & set(env))
    def test_low_memory_prevents_any_gradle_or_java_process(self):
        with patch.object(android,'memory_status',return_value={'free_ram_bytes':1,'free_commit_bytes':20*1024**3}),\
            patch.object(android,'java_identity') as java,patch.object(android,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'no build was started'):
                android.gradle(self.out/'android-workspace',self.out,[':app:assembleRelease'])
        java.assert_not_called();run.assert_not_called()
        self.assertFalse(json.loads((self.out/'android-memory.json').read_text())['sufficient'])
    def test_low_commit_also_prevents_gradle(self):
        with patch.object(android,'memory_status',return_value={'free_ram_bytes':20*1024**3,'free_commit_bytes':1}):
            with self.assertRaises(RuntimeError):android.require_gradle_memory(self.out,'commit')
    def test_gradle_keeps_strict_locks_single_worker_and_no_watcher(self):
        with patch.object(android,'require_gradle_memory'),patch.object(android,'java_identity'),patch.object(android,'run',return_value=0) as run:
            self.assertEqual(android.gradle(self.out/'android-workspace',self.out,[':app:assembleRelease']),0)
        args=run.call_args.args[0];env=run.call_args.kwargs['env']
        for flag in ('--no-watch-fs','--no-daemon','--max-workers=1','--dependency-verification=strict','--no-build-cache'):
            self.assertIn(flag,args)
        self.assertNotIn('VEDAMRIT_SIGNING_STORE_PASSWORD',env)
        self.assertFalse(any('trust-all' in str(arg) for arg in args))
    def test_unknown_signing_environment_is_rejected(self):
        with patch.object(android,'require_gradle_memory'),patch.object(android,'java_identity'),patch.object(android,'run') as run:
            with self.assertRaises(ValueError):android.gradle(self.out/'android-workspace',self.out,[],test_signing={'unexpected':'synthetic'})
        run.assert_not_called()
    def test_java_requires_exact_patch_and_provider(self):
        with patch.dict(os.environ,{'JAVA_HOME':str(self.out)}),patch.object(android.subprocess,'run') as run:
            for text in ('openjdk version "17.0.20.1" Microsoft','openjdk version "17.0.21.0.2" OtherVendor'):
                run.return_value=subprocess.CompletedProcess([],0,'',text)
                with self.assertRaises(ValueError):android.java_identity()
            run.return_value=subprocess.CompletedProcess([],0,'','openjdk version "17.0.21.0.2" Microsoft')
            self.assertIn('Microsoft',android.java_identity())
            self.assertEqual(run.call_args.kwargs['timeout'],15)
    def android_main(self,build_only):
        work=self.out/'android-workspace';work.mkdir()
        apk=work/'app/build/outputs/apk/release/app-release-unsigned.apk';apk.parent.mkdir(parents=True);apk.write_bytes(b'synthetic-apk')
        inventory=work/'app/build/release-evidence/maven-components.tsv';inventory.parent.mkdir(parents=True);inventory.write_text('example:fixture\t1\n')
        with patch.object(sys,'argv',['android','--out',str(self.out),*(['--build-only'] if build_only else [])]),\
            patch.object(android,'owned_output',return_value=self.out),patch.object(android,'workspace',return_value=work),\
            patch.object(android,'require_gradle_memory'),patch.object(android,'java_identity',return_value='test identity'),\
            patch.object(android,'gradle',return_value=0) as gradle:
            return android.main(),gradle.call_args_list
    def test_build_only_does_not_rerun_or_claim_historical_tests(self):
        code,calls=self.android_main(True)
        self.assertEqual(code,0);self.assertEqual(len(calls),2)
        self.assertFalse(any('testDebugUnitTest' in str(call) for call in calls))
        self.assertFalse((self.out/'debug-tests.json').exists())
        self.assertFalse(json.loads((self.out/'android-build.json').read_text())['unit_tests_requested'])
    def test_default_mode_cannot_pass_with_zero_junit_tests(self):
        code,calls=self.android_main(False)
        self.assertEqual(code,1);self.assertEqual(len(calls),1)
        self.assertFalse(json.loads((self.out/'android-build.json').read_text())['test_evidence_valid'])
    def test_reviewed_compiled_network_policy_is_accepted(self):artifact.validate_network_security(NETWORK)
    def test_typed_user_certificate_is_rejected_even_with_system_anchor(self):
        value=NETWORK+'      E: certificates (line=6)\n        A: src(0x01010525)="user" (Raw: "user")\n'
        with self.assertRaises(ValueError):artifact.validate_network_security(value)
    def test_mixed_cleartext_permissions_cannot_hide_behind_one_false_value(self):
        with self.assertRaises(ValueError):artifact.validate_network_security(NETWORK+'    A: cleartextTrafficPermitted=true\n')
    def test_domain_or_debug_network_overrides_require_review(self):
        for element in ('domain-config','debug-overrides'):
            with self.assertRaises(ValueError):artifact.validate_network_security(NETWORK+'  E: '+element+' (line=8)\n')
    def test_absent_or_custom_certificate_authority_fails_closed(self):
        for policy in (NETWORK.replace('A: src="system" (Raw: "system")',''),NETWORK.replace('"system"','"@raw/custom_ca"')):
            with self.assertRaises(ValueError):artifact.validate_network_security(policy)
    def test_unrelated_attribute_substring_does_not_prove_cleartext_denied(self):
        self.assertFalse(artifact.false_field('A: fakecleartextTrafficPermitted=false','cleartextTrafficPermitted'))
    def test_aapt_full_android_namespace_is_parsed_exactly(self):
        value='A: http://schemas.android.com/apk/res/android:allowBackup(0x01010280)=false'
        self.assertTrue(artifact.false_field(value,'allowBackup'))
        self.assertFalse(artifact.false_field(value.replace('false','true'),'allowBackup'))
    def test_payload_comparison_detects_replaced_dex(self):
        first=self.out/'first.apk';second=self.out/'second.apk'
        with zipfile.ZipFile(first,'w') as out:out.writestr('classes.dex',b'original')
        with zipfile.ZipFile(second,'w') as out:out.writestr('classes.dex',b'changed')
        self.assertNotEqual(artifact.apk_payload(first),artifact.apk_payload(second))
    def test_signing_metadata_does_not_change_payload_identity(self):
        first=self.out/'first.apk';second=self.out/'second.apk'
        with zipfile.ZipFile(first,'w') as out:out.writestr('classes.dex',b'original')
        with zipfile.ZipFile(second,'w') as out:
            out.writestr('classes.dex',b'original');out.writestr('META-INF/TEST.RSA',b'synthetic')
        self.assertEqual(artifact.apk_payload(first),artifact.apk_payload(second))
    def test_signing_certificate_must_be_unambiguous(self):
        digest='a'*64
        self.assertEqual(artifact.signature_fingerprint('Signer #1 certificate SHA-256 digest: '+digest),digest)
        for text in ('Signer #1 public key SHA-256 digest: '+digest,'Signer #1 certificate SHA-256 digest: '+digest+'\nSigner #2 certificate SHA-256 digest: '+digest):
            with self.assertRaises(ValueError):artifact.signature_fingerprint(text)
    def test_provisioning_nonzero_exit_never_emits_success(self):
        with patch.object(provision.sys,'version_info',(3,13,18)),patch.object(provision.venv,'EnvBuilder'),patch.object(provision,'run',return_value=1):
            self.assertEqual(provision.provision(self.out),1)
        self.assertFalse((self.out/'provisioned.json').exists())
        self.assertFalse(json.loads((self.out/'provision-failure.json').read_text())['complete'])
    def test_provisioning_timeout_is_recorded_and_stops_without_success(self):
        with patch.object(provision.sys,'version_info',(3,13,18)),patch.object(provision.venv,'EnvBuilder'),\
            patch.object(provision,'run',side_effect=subprocess.TimeoutExpired('synthetic',1200)):
            self.assertEqual(provision.provision(self.out),1)
        self.assertEqual(json.loads((self.out/'provision-failure.json').read_text())['error_type'],'TimeoutExpired')
        self.assertFalse((self.out/'provisioned.json').exists())
    def test_provisioning_keeps_hashes_tls_registry_isolation_and_timeouts(self):
        with patch.object(provision.sys,'version_info',(3,13,18)),patch.object(provision.venv,'EnvBuilder'),patch.object(provision,'run',return_value=0) as run:
            self.assertEqual(provision.provision(self.out),0)
        calls=run.call_args_list;commands=[list(map(str,call.args[0])) for call in calls]
        downloads=[call for call in calls if list(map(str,call.args[0]))[1:3]==['python','install']]
        self.assertEqual(len(downloads),3)
        for call in downloads:
            self.assertEqual(call.kwargs['timeout'],1200)
            self.assertEqual(call.kwargs['env']['UV_HTTP_TIMEOUT'],'180')
            self.assertIn('--no-registry',call.args[0]);self.assertIn('--no-bin',call.args[0])
        self.assertTrue(any('--require-hashes' in cmd for cmd in commands))
        self.assertTrue(any(cmd[1:3]==['pip','check'] for cmd in commands))
        self.assertFalse(any(any('insecure' in arg or 'trusted-host' in arg for arg in cmd) for cmd in commands))
    def test_existing_provisioning_output_is_never_overwritten(self):
        sentinel=self.out/'preserve.txt';sentinel.write_text('previous success')
        with patch.object(sys,'argv',['provision','--out',str(self.out)]),patch.object(provision,'owned_output') as output:
            with self.assertRaises(ValueError):provision.main()
        output.assert_not_called();self.assertEqual(sentinel.read_text(),'previous success')

if __name__=='__main__':unittest.main()
