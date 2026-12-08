from pathlib import Path
import hashlib,tempfile,unittest
from .gate_policy import MANDATORY,summarize,test_status

class MandatoryGateTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name);self.file=self.root/'proof.json';self.file.write_text('verified')
        self.proof={'path':'proof.json','sha256':hashlib.sha256(self.file.read_bytes()).hexdigest()}
    def gates(self):return {name:{'status':'passed','source_fingerprint':'source-A','evidence':[self.proof]} for name in MANDATORY}
    def test_every_mandatory_gate_is_required(self):
        for name in MANDATORY:
            gates=self.gates();del gates[name]
            self.assertFalse(summarize(gates,'source-A',self.root)['release_gate_passed'])
    def test_a_single_failed_security_gate_blocks_release(self):
        gates=self.gates();gates['python-vulnerabilities']['status']='failed'
        self.assertFalse(summarize(gates,'source-A',self.root)['release_gate_passed'])
    def test_incomplete_external_models_are_not_waived_by_other_passes(self):
        gates=self.gates();gates['voice-inference']['status']='incomplete'
        self.assertFalse(summarize(gates,'source-A',self.root)['release_gate_passed'])
    def test_source_change_invalidates_old_test_proof(self):
        self.assertFalse(summarize(self.gates(),'source-B',self.root)['release_gate_passed'])
    def test_modified_evidence_cannot_reuse_a_pass(self):
        self.file.write_text('tampered')
        self.assertFalse(summarize(self.gates(),'source-A',self.root)['release_gate_passed'])
    def test_outside_evidence_cannot_be_imported(self):
        gates=self.gates();gates['secrets']['evidence']=[{'path':'../outside','sha256':'x'}]
        self.assertFalse(summarize(gates,'source-A',self.root)['release_gate_passed'])
    def test_unknown_status_and_missing_proof_fail_closed(self):
        gates=self.gates();gates['secrets']['status']='success';gates['android-build']['evidence']=[]
        self.assertFalse(summarize(gates,'source-A',self.root)['release_gate_passed'])
    def test_zero_tests_are_incomplete(self):self.assertEqual(test_status({'tests':0,'passed':0}),'incomplete')
    def test_skips_are_not_passes(self):self.assertEqual(test_status({'tests':5,'passed':4,'skipped':1}),'incomplete')
    def test_test_error_is_a_failure(self):self.assertEqual(test_status({'tests':5,'passed':4,'errors':1}),'failed')
    def test_all_verified_tests_pass(self):self.assertEqual(test_status({'tests':5,'passed':5}),'passed')
    def test_full_current_proof_is_accepted(self):self.assertTrue(summarize(self.gates(),'source-A',self.root)['release_gate_passed'])

if __name__=='__main__':unittest.main()
