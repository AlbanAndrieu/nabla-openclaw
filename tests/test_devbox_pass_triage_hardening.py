"""Hermetic regression tests; never contact GitHub, LAN or a real model."""
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/coder/devbox-pass-triage.py'
SPEC = importlib.util.spec_from_file_location('pass_triage', SCRIPT)
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)

FAKE_GH = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p = Path(os.environ['FAKE']); d=json.loads((p/'gh.json').read_text()); a=sys.argv[1:]
if a[:2]==['pr','list']:
    if d.get('pr_fail'): sys.exit(1)
    print(json.dumps(d['prs']))
elif a[:2]==['run','list']:
    if d.get('ci_fail'): sys.exit(1)
    print(json.dumps(d['runs']))
elif a[:2]==['run','view']:
    print(d['logs'].get(a[2],''))
else: sys.exit(2)
'''
FAKE_GATE = '''#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
p=Path(os.environ['FAKE']); name=Path(sys.argv[0]).name; args=sys.argv[1:]
def read(n, default):
    f=p/n; return f.read_text().strip() if f.exists() else default
with (p/'calls').open('a') as f: f.write(name+' '+repr(args)+'\\n')
if name=='uv' and 'pytest' in args:
    print(read('pytest.out','1 passed in 0.01s')); sys.exit(int(read('pytest.code','0')))
if name=='node':
    print(read('node.out','TAP version 13\\nok 1 - red contract\\n1..1\\n# tests 1\\n# pass 1')); sys.exit(int(read('node.code','0')))
if name=='npm' and 'quality:agent:publish' in args:
    print('QG_PUBLISH_PROOF_OK'); sys.exit(int(read('publish.code','0')))
if name=='npm' and args and args[0]=='ci':
    time.sleep(float(read('gate.sleep','0')))
if name=='just': time.sleep(float(read('gate.sleep','0')))
if name=='just' or name=='npm' and 'test:unit' in args:
    print(read('gate.out','12 passed')); sys.exit(int(read('gate.code','0')))
sys.exit(0)
'''

class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        d=Path(self.tmp.name); self.ws=d/'ws'; self.fake=d/'fake'; self.bin=d/'bin'
        for p in (self.ws,self.fake,self.bin): p.mkdir()
        for name,body in {'gh':FAKE_GH, 'uv':FAKE_GATE,'just':FAKE_GATE,'node':FAKE_GATE,'npm':FAKE_GATE,
                          'clone-repo':'#!/bin/sh\nexec git clone -q "$FAKE/origin.git" "$1"\n'}.items():
            (self.bin/name).write_text(body); (self.bin/name).chmod(0o755)
        (d/'gitconfig').touch()
        self.env={**os.environ,'PATH':str(self.bin)+':'+os.environ['PATH'],'FAKE':str(self.fake),
                  'CLONE_REPO':str(self.bin/'clone-repo'),'PASS_TRIAGE_WAIT':'0.3',
                  'PASS_TRIAGE_PROMETHEUS':'http://127.0.0.1:9','GIT_CONFIG_GLOBAL':str(d/'gitconfig'),
                  'GIT_CONFIG_NOSYSTEM':'1','GIT_AUTHOR_NAME':'fixture','GIT_AUTHOR_EMAIL':'fixture@example.invalid',
                  'GIT_COMMITTER_NAME':'fixture','GIT_COMMITTER_EMAIL':'fixture@example.invalid'}
        self.src=d/'src'; self.src.mkdir()
        self.git(self.src,'init','-q','-b','master')
        (self.src/'docs').mkdir(); (self.src/'unit-tests').mkdir(); (self.src/'tests').mkdir(); (self.src/'uv.lock').touch()
        (self.src/'unit-tests/x.test.mjs').write_text('test("red contract", () => {});\n')
        (self.src/'tests/test_x.py').write_text('def test_x(): pass\n')
        (self.src/'app.js').write_text('const x = 1;\n')
        self.roadmap('CODED')
        self.git(self.src,'add','.'); self.git(self.src,'commit','-qm','initial')
        self.sha=self.git(self.src,'rev-parse','HEAD')
        self.git(d,'clone','-q','--bare',str(self.src),str(self.fake/'origin.git'))
        self.repo='fastapi-sample'; self.clone=self.ws/self.repo
        self.data(prs=[],runs=[self.ci()])

    def roadmap(self,status):
        for p in ('quality-roadmap.md','homelab-roadmap.md','stripe-hardening-roadmap.md','engineering-roadmap.md','homelab-security-roadmap.md'):
            (self.src/'docs'/p).write_text(f'> Réconciliation mise à jour le {time.strftime("%Y-%m-%d")}\n| A1 | {status} |\n')

    def git(self,cwd,*args):
        return subprocess.run(['git',*args],cwd=cwd,env=self.env,check=True,capture_output=True,text=True).stdout.strip()

    def ci(self,conclusion='success',sha=None):
        return {'workflowName':'CI','conclusion':conclusion,'status':'completed','databaseId':1,'headSha':sha or self.sha}

    def data(self,**kw):
        p=self.fake/'gh.json'; d=json.loads(p.read_text()) if p.exists() else {'prs':[],'runs':[],'logs':{}}
        d.update(kw); p.write_text(json.dumps(d))

    def set(self,**kw):
        for k,v in kw.items(): (self.fake/k.replace('_','.')).write_text(str(v))

    def command(self,cmd):
        return [sys.executable,str(SCRIPT),cmd,self.repo]

    def run_triage(self,cmd):
        r=subprocess.run(self.command(cmd),cwd=self.ws,env=self.env,capture_output=True,text=True,timeout=20)
        self.assertEqual(r.returncode,0,r.stderr); return r.stdout

    def site(self):
        self.repo='nabla-site-alban'; self.clone=self.ws/self.repo

    def commit(self):
        (self.clone/'app.js').write_text('const x = 2;\n'); self.git(self.clone,'commit','-qam','fix: real code')

    def pr(self, branch, sha=None, **kw):
        return {'number':367,'headRefName':branch,'headRefOid':sha or self.sha,'baseRefName':'master',
                'isDraft':True,'isCrossRepository':False,'url':'https://example.invalid/pr/367',
                'mergeable':'MERGEABLE','mergeStateStatus':'CLEAN','statusCheckRollup':[{'conclusion':'SUCCESS'}],**kw}

    def test_existing_draft_reused_and_pinned(self):
        branch='openclaw/roadmap-pass-20261205'
        self.git(self.src,'push',str(self.fake/'origin.git'),f'HEAD:refs/heads/{branch}')
        self.data(prs=[self.pr(branch)])
        out=self.run_triage('start'); self.assertIn('#', out); self.assertIn(branch,out)
        self.assertEqual(self.git(self.clone,'branch','--show-current'),branch)
        self.assertEqual(self.git(self.clone,'rev-parse','HEAD'),self.sha)

    def test_github_failure_does_not_create_branch(self):
        self.data(pr_fail=True)
        out=self.run_triage('start'); self.assertIn('ITEM : BLOQUÉ',out); self.assertIn('PR_GUARD_GITHUB_UNAVAILABLE',out)
        self.assertEqual(self.git(self.clone,'branch','--show-current'),'master')
        self.assertIn('NO_REPLY : interdit',self.run_triage('report'))

    def test_other_writer_draft_never_shared_and_files_never_overlap(self):
        # 11/12 : les Drafts #566/#567 du propriétaire ne bloquent plus nabla-compose.
        self.data(prs=[self.pr('feat/other',files=[{'path':'app.js'}])])
        out=self.run_triage('start'); self.assertNotIn('PR_SELECTION',out); self.assertNotIn('#367',out)
        self.assertTrue(self.git(self.clone,'branch','--show-current').startswith('openclaw/roadmap-pass-'))
        self.commit(); self.run_triage('check')
        out=self.run_triage('report'); self.assertIn('PR concurrente sur les mêmes fichiers : app.js',out)
        self.assertNotIn('PUBLICATION_AUTORISÉE',out)
        self.data(prs=[self.pr('feat/other',files=[{'path':'docs/other.md'}])])
        out=self.run_triage('report'); self.assertNotIn('PR concurrente',out)

    def test_two_pass_drafts_still_need_arbitration(self):
        self.data(prs=[self.pr('openclaw/roadmap-pass-20261201'),dict(self.pr('openclaw/roadmap-pass-20261202'),number=368)])
        self.assertIn('PR_SELECTION',self.run_triage('start'))
        self.assertEqual(self.git(self.clone,'branch','--show-current'),'master')

    def test_owner_ready_pr_does_not_block_a_new_branch(self):
        # 10-11/12 : la #565 Ready du propriétaire bloquait toutes les passes nabla-compose.
        self.data(prs=[self.pr('feat/ctem', isDraft=False, statusCheckRollup=[{'conclusion':'FAILURE'}])])
        out=self.run_triage('start'); self.assertNotIn('PR_SELECTION',out); self.assertNotIn('#367',out)
        self.assertTrue(self.git(self.clone,'branch','--show-current').startswith('openclaw/roadmap-pass-'))

    def test_dirty_untracked_is_not_a_proof(self):
        self.run_triage('start'); (self.clone/'untracked.txt').write_text('x')
        self.assertIn('ARBRE_NON_COMMITÉ',self.run_triage('check'))
        out=self.run_triage('report'); self.assertIn('NO_REPLY : interdit',out); self.assertIn('arbre non propre',out)
        self.assertNotIn('PUBLICATION_AUTORISÉE',out)

    def test_red_gate_wins_over_roadmap(self):
        self.set(gate_code=1,gate_out='error: unit test failed')
        out=self.run_triage('start'); self.assertIn('ITEM : PORTE : FAIL',out)
        self.assertIn('NO_REPLY : interdit',self.run_triage('report'))

    def test_wait_uses_one_gate_and_same_result(self):
        self.set(gate_sleep=2)
        first=subprocess.Popen(self.command('start'),cwd=self.ws,env=self.env,stdout=subprocess.PIPE,text=True)
        self.addCleanup(lambda: first.kill() if first.poll() is None else None)
        deadline=time.monotonic()+10
        while not (self.fake/'calls').exists():
            self.assertLess(time.monotonic(),deadline); time.sleep(.02)
        self.assertIn('EN_COURS : relance exactement la même commande',self.run_triage('start'))
        out,_=first.communicate(timeout=10)
        self.assertEqual(out,self.run_triage('start'))
        self.assertEqual((self.fake/'calls').read_text().count('just '),1)

    def test_red_master_test_not_proposal_or_green_after_fix(self):
        self.data(runs=[self.ci('failure')],logs={'1':'FAILED tests/test_x.py::test_x - AssertionError: x'})
        self.set(pytest_code=1)
        out=self.run_triage('start'); self.assertIn('ITEM : TEST_ROUGE',out); self.assertIn('jamais dans Propositions',out)
        self.commit(); self.set(pytest_code=0)
        self.assertIn('VERT',self.run_triage('check'))
        out=self.run_triage('report'); self.assertIn('Icône : ⚠️',out); self.assertIn('NO_REPLY : interdit',out)
        self.assertIn('CI master rouge',out); self.assertIn('PUBLICATION_AUTORISÉE',out)

    def test_unknown_or_skipped_ci_not_green(self):
        self.data(runs=[self.ci(sha='0'*40)])
        self.assertIn('CI_NON_VÉRIFIÉE',self.run_triage('start'))
        out=self.run_triage('report'); self.assertIn('CI master rouge ou non vérifiée',out); self.assertIn('NO_REPLY : interdit',out)

    def test_pushed_branch_without_pr_asks_for_one_draft(self):
        # bababou 13/12 : branche poussée sans PR, la passe s'arrêtait sans ouvrir la Draft.
        self.data(runs=[self.ci('failure')],logs={'1':'FAILED tests/test_x.py::test_x - AssertionError: x'})
        self.run_triage('start'); self.commit(); self.run_triage('check')
        out=self.run_triage('report'); self.assertIn('PUBLICATION_AUTORISÉE',out); self.assertIn('gh pr create --draft',out)
        branch=self.git(self.clone,'branch','--show-current')
        self.git(self.clone,'push','-q','origin',f'HEAD:refs/heads/{branch}')
        out=self.run_triage('report'); self.assertIn('PR_DRAFT_À_CRÉER',out)
        self.assertIn(f'gh pr create --draft --base master --head {branch}',out)
        # La Draft ouverte, la consigne disparaît.
        self.data(prs=[self.pr(branch,sha=self.git(self.clone,'rev-parse','HEAD'))])
        self.assertNotIn('PR_DRAFT_À_CRÉER',self.run_triage('report'))

    def test_skipped_follow_up_does_not_block_when_ci_is_green(self):
        # bababou 13/12 : un suivi post-merge sauté imposait CI_NON_VÉRIFIÉE à chaque passe.
        follow=dict(self.ci('skipped'),workflowName='Post-merge Quality Follow-up',databaseId=2)
        self.data(runs=[follow,self.ci()])
        self.assertNotIn('CI_NON_VÉRIFIÉE',self.run_triage('start'))
        self.assertNotIn('CI master rouge ou non vérifiée',self.run_triage('report'))

    def test_skipped_run_alone_is_not_green(self):
        # Sans aucun run vert sur le SHA, un run sauté ne prouve rien.
        self.data(runs=[self.ci('skipped')])
        self.assertIn('CI_NON_VÉRIFIÉE',self.run_triage('start'))

    def test_proven_draft_continues_roadmap_despite_master_ci(self):
        # bababou #311 : le correctif de la CI master attend la fusion ; la passe avance.
        branch='openclaw/roadmap-pass-20261210'
        self.git(self.src,'switch','-qc',branch); (self.src/'app.js').write_text('const x = 3;\n')
        self.git(self.src,'commit','-qam','fix: ci'); head=self.git(self.src,'rev-parse','HEAD')
        self.git(self.src,'push','-q',str(self.fake/'origin.git'),f'HEAD:refs/heads/{branch}')
        for runs in ([self.ci('failure')],[self.ci(sha='0'*40)]):
            with self.subTest(runs=runs[0]['conclusion']):
                self.data(prs=[self.pr(branch,sha=head)],runs=runs,logs={'1':'error: build failed'})
                out=self.run_triage('start'); self.assertIn('ITEM : ROADMAP',out)
                out=self.run_triage('report'); self.assertIn('CI master',out); self.assertNotIn('CI master : verte',out)
        # Sans Draft prouvée, test_unknown_or_skipped_ci_not_green garde CI_NON_VÉRIFIÉE imposée.

    def test_site_offline_pass_is_not_l3(self):
        self.site(); self.run_triage('start'); self.commit(); self.set(publish_code=1)
        out=self.run_triage('check'); self.assertIn('Porte : PASS',out); self.assertIn('Publication L3 : FAIL',out)
        out=self.run_triage('report'); self.assertIn('PUBLICATION_BLOQUÉE',out); self.assertNotIn('PUBLICATION_AUTORISÉE',out)

    def test_report_before_start_no_silence(self):
        self.assertIn('NO_REPLY : interdit',self.run_triage('report'))

    def test_open_roadmap_no_silence_even_on_green_gate(self):
        self.assertIn('ITEM : ROADMAP',self.run_triage('start'))
        self.assertIn('NO_REPLY : interdit',self.run_triage('report'))

    def test_sha_cache_and_recheck_after_commit(self):
        self.run_triage('start'); self.run_triage('check'); self.run_triage('check')
        self.assertEqual((self.fake/'calls').read_text().count('just '),1)
        self.commit(); self.run_triage('check'); self.run_triage('check')
        self.assertEqual((self.fake/'calls').read_text().count('just '),2)

    def test_node_red_test_location(self):
        tests,_=triage.parse_failed_log("not ok 3 - red contract\nlocation: '/x/unit-tests/x.test.mjs:4:1'")
        self.assertEqual(tests[0]['node'],'unit-tests/x.test.mjs::red contract')

    def test_start_rejects_stale_sha_after_commit(self):
        self.run_triage('start')
        self.commit()
        self.assertIn('BLOCAGE_CACHE', self.run_triage('start'))
        self.assertIn('Porte : PASS', self.run_triage('check'))

    def test_protected_workflow_in_history_blocks_publication_even_after_revert(self):
        self.run_triage('start')
        path = self.clone / '.github/workflows/x.yml'
        path.parent.mkdir(parents=True)
        path.write_text('name: forbidden\n')
        self.git(self.clone, 'add', '.')
        self.git(self.clone, 'commit', '-qm', 'change forbidden workflow')
        self.git(self.clone, 'revert', '--no-edit', 'HEAD')
        self.commit()
        self.run_triage('check')
        report = self.run_triage('report')
        self.assertIn('GARDE_FOU', report)
        self.assertNotIn('PUBLICATION_AUTORISÉE', report)

    def test_report_refreshes_ci_and_never_reuses_a_green_snapshot(self):
        self.run_triage('start')
        self.data(runs=[self.ci('failure')])
        report = self.run_triage('report')
        self.assertIn('CI master : UNVERIFIED (lecture finale non verte)', report)
        self.assertNotIn('CI master : verte', report)
        self.assertIn('NO_REPLY : interdit', report)

    def test_existing_draft_behind_is_not_merged_or_rewritten(self):
        branch = 'openclaw/roadmap-pass-20261205'
        self.git(self.src, 'push', str(self.fake/'origin.git'), f'HEAD:refs/heads/{branch}')
        self.data(prs=[self.pr(branch)])
        (self.src/'app.js').write_text('const x = 10;\n')
        self.git(self.src, 'commit', '-qam', 'master advanced')
        self.git(self.src, 'push', str(self.fake/'origin.git'), 'master')
        out = self.run_triage('start')
        self.assertIn('PR_GUARD_BASE_STALE', out)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD'), self.sha)
        self.assertNotIn('PUBLICATION_AUTORISÉE', self.run_triage('report'))

    @unittest.skipUnless(shutil.which('node'), 'requires the locally installed Node executable')
    def test_real_node_replay_red_green_and_skip(self):
        self.site()
        node = shutil.which('node')
        (self.bin/'node').write_text(f'#!/bin/sh\nexec "{node}" "$@"\n')
        path = self.src/'unit-tests/x.test.mjs'
        path.write_text("import {test} from 'node:test'; import assert from 'node:assert/strict'; test('red contract', () => assert.equal(2, 3));\n")
        self.git(self.src, 'commit', '-qam', 'fixture: real Node red')
        self.git(self.src, 'push', str(self.fake/'origin.git'), 'master')
        self.sha = self.git(self.src, 'rev-parse', 'HEAD')
        self.data(runs=[self.ci('failure')], logs={'1': "not ok 1 - red contract\nlocation: '/fixture/unit-tests/x.test.mjs:4:1'"})
        self.assertIn('ROUGE sur la branche', self.run_triage('start'))
        path = self.clone/'unit-tests/x.test.mjs'
        path.write_text("import {test} from 'node:test'; import assert from 'node:assert/strict'; test('red contract', () => assert.equal(3, 3));\n")
        self.git(self.clone, 'commit', '-qam', 'fixture: real Node green')
        self.assertIn('VERT sur la branche', self.run_triage('check'))
        path.write_text("import {test} from 'node:test'; test.skip('red contract', () => {});\n")
        self.git(self.clone, 'commit', '-qam', 'fixture: skipped')
        self.assertIn('NON_VÉRIFIÉ sur la branche', self.run_triage('check'))

if __name__=='__main__': unittest.main()
