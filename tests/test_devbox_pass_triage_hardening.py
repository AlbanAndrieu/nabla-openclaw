"""Hermetic regression tests; never contact GitHub, LAN or a real model."""
import functools
import http.server
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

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
elif a[:2]==['pr','view'] and 'pr_view' in d:
    print(json.dumps(d['pr_view']))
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

class QuietFiles(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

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
                  'PASS_TRIAGE_PROMETHEUS':'http://127.0.0.1:9','PASS_TRIAGE_GATUS':'http://127.0.0.1:9','GIT_CONFIG_GLOBAL':str(d/'gitconfig'),
                  'PASS_TRIAGE_STATE':str(d/'state'),'PASS_TRIAGE_BUDGET':str(d/'budget.json'),
                  'PASS_TRIAGE_SANDBOXES':str(d/'sandboxes'),'PASS_TRIAGE_REMOTE':str(self.fake/'origin.git'),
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

    def test_most_recent_pass_draft_is_reused_whatever_its_date(self):
        # 16/12 : deux Drafts de passe arrêtaient la passe (PR_SELECTION) ; la plus récente la porte.
        for day in ('20261201','20261202'):
            self.git(self.src,'push','-q',str(self.fake/'origin.git'),f'HEAD:refs/heads/openclaw/roadmap-pass-{day}')
        self.data(prs=[self.pr('openclaw/roadmap-pass-20261201'),
                       self.pr('openclaw/roadmap-pass-20261202',number=368,url='https://example.invalid/pr/368')])
        out=self.run_triage('start'); self.assertNotIn('BLOQUÉ',out); self.assertIn('Draft #368 reprise',out)
        self.assertEqual(self.git(self.clone,'branch','--show-current'),'openclaw/roadmap-pass-20261202')

    def test_without_pass_draft_the_roadmap_draft_is_joined(self):
        # nabla-compose #634 (passe, un seul fichier de roadmap) doublonnait la Draft #636.
        branch='feat/roadmap-lot-20261216'
        self.git(self.src,'push','-q',str(self.fake/'origin.git'),f'HEAD:refs/heads/{branch}')
        self.data(prs=[self.pr('feat/other',number=366,files=[{'path':'docs/other.md'}]),
                       self.pr(branch,files=[{'path':'docs/engineering-roadmap.md'}]),
                       self.pr('feat/ready',number=369,isDraft=False,files=[{'path':'docs/engineering-roadmap.md'}])])
        out=self.run_triage('start'); self.assertIn('Draft #367 reprise',out)
        self.assertEqual(self.git(self.clone,'branch','--show-current'),branch)
        self.commit(); self.assertIn('Porte : PASS',self.run_triage('check'))
        out=self.run_triage('report'); self.assertIn(f'git push -u origin {branch}',out)
        self.assertNotIn('arbre non propre ou branche non autorisée',out)

    def leave_draft(self, state, delivered=False, draft=False):
        """Passe qui reprend la Draft #367, commite, puis voit la PR changer d'état avant sa publication."""
        old='docs/lot-20261227'
        self.git(self.src,'switch','-q','-C',old,'master'); (self.src/'lot.js').write_text('const lot = 1;\n')
        self.git(self.src,'add','lot.js'); self.git(self.src,'commit','-qm','feat: lot du propriétaire')
        head=self.git(self.src,'rev-parse','HEAD'); self.git(self.src,'push','-q',str(self.fake/'origin.git'),old)
        files=[{'path':'docs/engineering-roadmap.md'},{'path':'app.js'}]
        self.data(prs=[self.pr(old,sha=head,files=files)])
        self.assertIn('Draft #367 reprise',self.run_triage('start'))
        self.commit(); self.assertIn('Porte : PASS',self.run_triage('check'))
        sha=self.git(self.clone,'rev-parse','HEAD')
        self.data(prs=[self.pr(old,sha=head,files=files,isDraft=draft)] if state=='OPEN' else [],
                  pr_view={'state':state,'isDraft':draft,'commits':[{'oid':head}]+[{'oid':sha}]*delivered})
        return old, sha, self.run_triage('report')

    def test_ready_pr_is_followed_by_a_new_draft(self):
        # 28/12 : fastapi-sample #668 passée en Ready pendant la passe, correctif prouvé jamais publié.
        old, sha, out = self.leave_draft('OPEN')
        branch=self.git(self.clone,'branch','--show-current')
        self.assertTrue(branch.startswith('openclaw/roadmap-pass-')); self.assertNotEqual(branch,old)
        self.assertEqual(self.git(self.clone,'rev-parse','HEAD'),sha)  # même SHA : la porte déjà verte reste valable
        self.assertIn(f'git push -u origin {branch} ; puis gh pr create --draft --base master',out)
        self.assertIn("NOUVELLE_PR : la PR #367 n'est plus en Draft",out)
        self.assertNotIn('PR concurrente',out); self.assertNotIn('SAUVEGARDE',out)
        self.assertIn(f'git push -u origin {branch} ;',self.run_triage('report'))  # rejouable, une seule branche
        self.git(self.clone,'push','-q','origin',branch)
        out=self.run_triage('report'); self.assertIn('PR_DRAFT_À_CRÉER',out); self.assertIn('NOUVELLE_PR',out)

    def test_closed_pr_keeps_only_the_commits_of_the_pass(self):
        _, sha, out = self.leave_draft('CLOSED')
        self.assertIn('a été fermée sans fusion',out); self.assertIn('pass-triage check fastapi-sample, puis report',out)
        self.assertNotIn('PUBLICATION_AUTORISÉE',out)
        self.assertNotEqual(self.git(self.clone,'rev-parse','HEAD'),sha)
        self.assertFalse((self.clone/'lot.js').exists())  # le travail refusé ne revient pas
        self.assertIn('Porte : PASS',self.run_triage('check'))
        self.assertIn('PUBLICATION_AUTORISÉE',self.run_triage('report'))

    def test_merged_pr_is_followed_from_the_new_master(self):
        self.leave_draft('MERGED')
        self.advance_master('lot.js','const lot = 1;\n','feat: lot du propriétaire (#367)')  # fusion squash
        self.assertIn('BASE_AVANCÉE',self.run_triage('report'))
        self.assertIn('Porte : PASS',self.run_triage('check'))
        out=self.run_triage('report'); self.assertIn('PUBLICATION_AUTORISÉE',out); self.assertIn('est déjà fusionnée',out)
        self.assertEqual(self.git(self.clone,'diff','--name-only','origin/master','HEAD'),'app.js')

    def stays(self, *args):
        old, _, out = self.leave_draft(*args)
        self.assertEqual(self.git(self.clone,'branch','--show-current'),old); self.assertNotIn('NOUVELLE_PR',out)

    def test_draft_keeps_its_branch(self):
        self.stays('OPEN',False,True)

    def test_commits_already_delivered_open_no_second_pr(self):
        self.stays('MERGED',True)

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
        # 21/12 (nabla-site-alban, A1 x4) : l'arbre non commité est sauvegardé dès report, une seule fois.
        self.assertIn('SAUVEGARDE : travail non publié poussé sur origin/openclaw/backup/salvage/', out)
        refs = self.git(self.fake/'origin.git', 'for-each-ref', '--format=%(refname:short)', 'refs/heads/openclaw/backup')
        self.assertEqual(self.git(self.fake/'origin.git', 'show', f'{refs}:untracked.txt'), 'x')
        self.assertIn('SAUVEGARDE : arbre non commité déjà sur origin', self.run_triage('report'))
        self.assertEqual(refs, self.git(self.fake/'origin.git', 'for-each-ref', '--format=%(refname:short)', 'refs/heads/openclaw/backup'))

    def test_red_gate_wins_over_roadmap(self):
        self.set(gate_code=1,gate_out='error: unit test failed')
        out=self.run_triage('start'); self.assertIn('ITEM : PORTE : FAIL',out)
        self.assertIn('NO_REPLY : interdit',self.run_triage('report'))

    def test_clean_tree_gate_lets_roadmap_through_but_not_publication(self):
        # 20/12 : `just offline` sur arbre propre (files=0, exit 0) imposait « PORTE : NOT_RUN ».
        self.set(gate_code=0,gate_out='OK: offline L1 syntax + whitespace checks passed, files=0, parsed=0')
        out=self.run_triage('start'); self.assertNotIn('ITEM : PORTE',out); self.assertIn('ITEM : ROADMAP',out)
        rep=self.run_triage('report'); self.assertNotIn('PUBLICATION_AUTORISÉE',rep); self.assertIn('NO_REPLY : interdit',rep)
        self.assertIn('PORTE : FAIL',triage.choose_item(self.repo,{"merge":"déjà à jour"},{"status":"FAIL"}))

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

    def test_existing_draft_behind_is_merged_then_pushed_fast_forward(self):
        # 16/12 : PR_GUARD_BASE_STALE arrêtait la passe ; merge neutre, push fast-forward, sans force.
        branch = 'openclaw/roadmap-pass-20261205'
        self.git(self.src, 'switch', '-qc', branch); (self.src/'docs/note.md').write_text('lot\n')
        self.git(self.src, 'add', '.'); self.git(self.src, 'commit', '-qm', 'docs: lot')
        draft = self.git(self.src, 'rev-parse', 'HEAD')
        self.git(self.src, 'push', '-q', str(self.fake/'origin.git'), f'HEAD:refs/heads/{branch}')
        self.git(self.src, 'switch', '-q', 'master')
        self.data(prs=[self.pr(branch, sha=draft)])
        # Un workflow modifié sur master n'est pas un changement protégé de la passe.
        (self.src/'.github/workflows').mkdir(parents=True)
        (self.src/'.github/workflows/ci.yml').write_text('name: ci\n')
        self.git(self.src, 'add', '.'); self.git(self.src, 'commit', '-qm', 'chore(release): 1.0.0 [skip ci]')
        self.git(self.src, 'push', '-q', str(self.fake/'origin.git'), 'master')
        out = self.run_triage('start')
        self.assertIn('synchronisée avec master par merge', out); self.assertNotIn('BLOQUÉ', out)
        head = self.git(self.clone, 'rev-parse', 'HEAD')
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD^1'), draft)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD^2'), self.git(self.src, 'rev-parse', 'master'))
        message = self.git(self.clone, 'log', '-1', '--format=%B')
        self.assertEqual(message, 'chore: synchroniser avec master'); self.assertNotRegex(message, r'skip|\[ci')
        out = self.run_triage('report')
        self.assertIn(f'PUBLICATION_AUTORISÉE : cd {self.repo} && git push -u origin {branch}', out)
        self.assertNotIn('GARDE_FOU', out)
        # Le moteur ne pousse rien lui-même.
        self.assertEqual(self.git(self.fake/'origin.git', 'rev-parse', branch), draft)
        self.git(self.clone, 'push', '-q', 'origin', f'HEAD:refs/heads/{branch}')
        self.assertEqual(self.git(self.fake/'origin.git', 'rev-parse', branch), head)

    def test_draft_in_conflict_with_master_is_left_untouched(self):
        branch = 'openclaw/roadmap-pass-20261205'
        self.git(self.src, 'switch', '-qc', branch); (self.src/'app.js').write_text('const x = 3;\n')
        self.git(self.src, 'commit', '-qam', 'feat: draft'); draft = self.git(self.src, 'rev-parse', 'HEAD')
        self.git(self.src, 'push', '-q', str(self.fake/'origin.git'), f'HEAD:refs/heads/{branch}')
        self.git(self.src, 'switch', '-q', 'master'); (self.src/'app.js').write_text('const x = 10;\n')
        self.git(self.src, 'commit', '-qam', 'master advanced')
        self.git(self.src, 'push', '-q', str(self.fake/'origin.git'), 'master')
        self.data(prs=[self.pr(branch, sha=draft)])
        out = self.run_triage('start')
        self.assertIn('PR_GUARD_BASE_CONFLICT', out); self.assertIn('git merge origin/master', out)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD'), draft)
        self.assertEqual(self.git(self.clone, 'status', '--porcelain'), '')
        self.assertNotIn('PUBLICATION_AUTORISÉE', self.run_triage('report'))

    def advance_master(self, path, text, message):
        self.git(self.src, 'switch', '-q', 'master'); (self.src/path).write_text(text)
        self.git(self.src, 'add', '.'); self.git(self.src, 'commit', '-qm', message)
        self.git(self.src, 'push', '-q', str(self.fake/'origin.git'), 'master')
        return self.git(self.src, 'rev-parse', 'HEAD')

    def test_skip_ci_release_reads_the_last_built_commit(self):
        # 20/12 (Astra) : master sur une release `[skip ci]` sans run imposait CI_NON_VÉRIFIÉE.
        self.advance_master('docs/CHANGELOG.md', '1.0.0\n', 'chore(release): 1.0.0 [skip ci]')
        self.assertNotIn('CI_NON_VÉRIFIÉE', self.run_triage('start'))
        self.assertNotIn('CI master rouge ou non vérifiée', self.run_triage('report'))
        # Négatif : le dernier commit construit est rouge, la release sautée ne le masque pas.
        self.data(runs=[self.ci('failure')], logs={'1': 'error: build failed'})
        self.assertIn('CI master rouge ou non vérifiée', self.run_triage('report'))

    def test_master_advancing_during_the_pass_replays_unpushed_commits(self):
        # 20/12 (Astra) : master a avancé pendant la passe, cinq commits sont restés locaux.
        self.run_triage('start'); self.commit()
        new = self.advance_master('docs/other.md', 'x\n', 'docs: master advanced')
        out = self.run_triage('check')
        self.assertIn('Porte : PASS', out); self.assertNotIn('PR_GUARD_BASE', out)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD^'), new)
        self.assertEqual(self.git(self.clone, 'log', '-1', '--format=%s'), 'fix: real code')
        self.assertIn('PUBLICATION_AUTORISÉE', self.run_triage('report'))

    def test_master_conflicting_with_the_pass_is_left_untouched(self):
        self.run_triage('start'); self.commit(); head = self.git(self.clone, 'rev-parse', 'HEAD')
        self.advance_master('app.js', 'const x = 10;\n', 'feat: master conflict')
        out = self.run_triage('check')
        self.assertIn('PR_GUARD_BASE_CONFLICT', out); self.assertIn('git rebase --onto origin/master', out)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD'), head)
        self.assertEqual(self.git(self.clone, 'status', '--porcelain'), '')

    def backups(self):
        return self.git(self.fake/'origin.git', 'for-each-ref', '--format=%(refname:short) %(objectname)', 'refs/heads/openclaw/backup')

    def test_blocked_publication_is_backed_up_without_pr(self):
        self.site(); self.run_triage('start'); self.commit(); self.set(publish_code=1); self.run_triage('check')
        out = self.run_triage('report'); head = self.git(self.clone, 'rev-parse', 'HEAD')
        self.assertIn('PUBLICATION_BLOQUÉE', out); self.assertIn('SAUVEGARDE : commits poussés sur origin/openclaw/backup/', out)
        # 22/12 : fiche de reprise (item, porte, motif) dans un commit sans changement posé sur la passe.
        [ref] = self.backups().split()[:1]
        origin = self.fake/'origin.git'
        self.assertEqual(self.git(origin, 'rev-parse', f'{ref}^'), head)
        self.assertEqual(self.git(origin, 'diff', '--stat', f'{ref}^', ref), '')
        fiche = self.git(origin, 'log', '-1', '--format=%B', ref)
        self.assertTrue(fiche.startswith("chore(openclaw): fiche de reprise d'une publication bloquée"))
        for trailer in ('Openclaw-Item: ', 'Openclaw-Base: ', 'Openclaw-Gate: ', 'Openclaw-PR: aucune', 'Openclaw-Blocker: '):
            self.assertIn(trailer, fiche)
        self.assertNotIn('Openclaw-Blocker: aucun\n', fiche + '\n')
        # Même état, même fiche : un second report ne crée pas de nouvelle sauvegarde.
        before = self.backups(); self.run_triage('report'); self.assertEqual(before, self.backups())
        branch = self.git(self.clone, 'branch', '--show-current')
        self.assertEqual(self.git(self.fake/'origin.git', 'branch', '--list', branch), '')

    def test_forbidden_history_is_never_backed_up(self):
        self.run_triage('start')
        path = self.clone/'.github/workflows/x.yml'; path.parent.mkdir(parents=True); path.write_text('name: x\n')
        self.git(self.clone, 'add', '.'); self.git(self.clone, 'commit', '-qm', 'ci: forbidden')
        self.run_triage('check'); out = self.run_triage('report')
        self.assertIn('SAUVEGARDE_REFUSÉE', out); self.assertEqual(self.backups(), '')

    def test_doc_only_pass_opens_no_draft_but_keeps_its_commits(self):
        # 20/12 : 40 % des PR des passes ne touchaient que la documentation.
        self.run_triage('start'); (self.clone/'docs/note.md').write_text('note\n')
        self.git(self.clone, 'add', '.'); self.git(self.clone, 'commit', '-qm', 'docs: note')
        self.run_triage('check'); out = self.run_triage('report')
        self.assertIn('DOC_SEULE', out); self.assertNotIn('PUBLICATION_AUTORISÉE', out)
        self.assertNotIn('gh pr create', out); self.assertIn('SAUVEGARDE :', out)

    def test_report_gives_the_telegram_title_with_repo_and_pr_link(self):
        # 20/12 : sur Telegram, « Correctifs testés localement, publication bloquée. », sans dépôt ni lien.
        self.run_triage('start')
        self.assertIn('Titre Telegram : ⚠️ fastapi-sample : aucun changement\n', self.run_triage('report'))
        branch = json.loads((self.ws/'triage'/self.repo/'state.json').read_text())['branch']
        self.data(prs=[self.pr(branch, sha=self.git(self.clone, 'rev-parse', 'HEAD'))])
        self.assertIn('Titre Telegram : ⚠️ fastapi-sample : aucun changement · '
                      'https://example.invalid/pr/367', self.run_triage('report'))

    def test_same_item_and_reserves_in_a_later_pass_is_a_one_line_repeat(self):
        # 20/12 : même item BB-03 et même blocage 403 republiés à 08:53 puis 11:48.
        self.run_triage('start')
        self.assertNotIn('RÉPÉTITION', self.run_triage('report'))
        self.assertNotIn('RÉPÉTITION', self.run_triage('report'))  # deux `report` d'une même passe
        self.new_pass()
        self.assertIn('RÉPÉTITION : même item et mêmes réserves que la passe du', self.run_triage('report'))
        self.data(runs=[self.ci('failure')]); self.new_pass()  # nouvelle réserve : CI master rouge
        self.assertNotIn('RÉPÉTITION', self.run_triage('report'))

    def new_pass(self):
        # Chaque passe a son espace neuf (triage/<repo>) et sa seconde de départ.
        shutil.rmtree(self.ws/'triage'); time.sleep(1.1); self.run_triage('start')

    def precheck(self):
        return self.run_triage('precheck').strip()

    def test_ready_pass_pr_waits_for_merge(self):
        # 22/12 : #27 nabla-yubikey sortie de Draft ; chaque passe refaisait P1 depuis master.
        self.data(prs=[self.pr('openclaw/roadmap-pass-20261221', number=27, isDraft=False)])
        self.assertEqual(self.precheck(), 'PRECHECK : IDLE (PR #27 de la passe prête, en attente de fusion)')
        self.data(prs=[self.pr('openclaw/roadmap-pass-20261221', number=27),  # Draft : la passe la reprend
                       self.pr('feat/ctem', number=28, isDraft=False)])  # PR du propriétaire : sans effet
        self.assertIn('PRECHECK : FIRE', self.precheck())

    def test_idle_pass_skips_the_next_until_master_or_a_pr_changes(self):
        # 20/12 : trois passes vides d'affilée sur nabla-compose réveillaient le modèle pour rien.
        self.assertIn('FIRE (aucune passe à vide', self.precheck())
        self.run_triage('start'); self.run_triage('check')
        self.assertIn('Pré-triage : passe à vide mémorisée', self.run_triage('report'))
        self.assertTrue(self.precheck().startswith('PRECHECK : IDLE'))
        self.data(prs=[self.pr('feat/other')])
        self.assertIn('FIRE (master ou PR ouvertes modifiés', self.precheck())
        self.data(prs=[])
        self.assertTrue(self.precheck().startswith('PRECHECK : IDLE'))
        self.advance_master('docs/other.md', 'x\n', 'docs: master advanced')
        self.assertIn('FIRE (master ou PR ouvertes modifiés', self.precheck())

    def test_a_pass_that_produced_work_is_never_idle(self):
        self.run_triage('start'); self.run_triage('check'); self.run_triage('report')
        self.assertTrue(self.precheck().startswith('PRECHECK : IDLE'))
        self.run_triage('start'); self.commit(); self.run_triage('check')
        self.assertNotIn('passe à vide mémorisée', self.run_triage('report'))
        self.assertIn('FIRE (aucune passe à vide', self.precheck())

    def test_idle_expires_and_unreadable_github_fires(self):
        self.run_triage('start'); self.run_triage('check'); self.run_triage('report')
        path = Path(self.env['PASS_TRIAGE_STATE'])/self.repo/'idle.json'
        idle = json.loads(path.read_text())
        self.data(pr_fail=True)
        self.assertIn('FIRE (master ou PR ouvertes illisibles', self.precheck())
        self.data(pr_fail=False)
        path.write_text(json.dumps(dict(idle, at=idle['at'] - 25 * 3600)))
        self.assertIn('FIRE (dernière passe à vide il y a plus de 24 h', self.precheck())

    def budget(self, spend, at=None, reset_days=2):
        reset = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() + reset_days * 86400 - 60))
        Path(self.env['PASS_TRIAGE_BUDGET']).write_text(json.dumps(
            {'spend': spend, 'max_budget': 90, 'budget_reset_at': reset, 'at': at or int(time.time())}))

    def test_low_budget_keeps_the_night_reserve(self):
        # 20/12 : les passes de jour ont épuisé la clé coder ; les quatre jobs de nuit ont échoué.
        self.budget(80)  # reste 10 USD < 2 nuits x 8 USD
        self.assertIn('IDLE (BUDGET : budget coder 80.00/90 USD, reste 10.00 < réserve de 2 nuit(s)', self.precheck())
        self.budget(70)  # reste 20 USD : la passe part
        self.assertIn('FIRE (aucune passe à vide', self.precheck())
        self.budget(89, at=int(time.time()) - 4 * 3600)  # budget périmé : le doute lance la passe
        self.assertIn('FIRE (aucune passe à vide', self.precheck())

    def test_workstation_off_idles_until_it_is_back(self):
        # 28/12 : Workstation éteinte jusqu'à 20:02, cinq passes de suite en « server_error ».
        page=self.fake/'api/v1/endpoints'; page.mkdir(parents=True)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(QuietFiles,directory=str(self.fake)))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        self.env['PASS_TRIAGE_GATUS']=f'http://127.0.0.1:{server.server_port}'
        for results, expected in (([False,False],'IDLE (Workstation éteinte'),([False,True],'FIRE'),([],'FIRE')):
            (page/'statuses').write_text(json.dumps([{'key':'ai_litellm','results':[{'success':False}]},
                {'key':'infrastructure_workstation-node-exporter','results':[{'success':ok} for ok in results]}]))
            self.assertIn('PRECHECK : '+expected,self.precheck())
        (page/'statuses').write_text('panne')
        self.assertIn('PRECHECK : FIRE',self.precheck())

    def test_exhausted_pass_route_idles_instead_of_a_local_fallback(self):
        # 22/12 : Astra à 121/120 USD sur 7 j, passes servies par bonsai-2:9b local, « aucun changement ».
        path = Path(self.env['PASS_TRIAGE_BUDGET'])
        for spend, expected in ((121, 'IDLE (BUDGET : route gpt-6-astra épuisée, 121/120 USD sur 7 j'),
                                (90, 'FIRE (aucune passe à vide')):
            path.write_text(json.dumps({'spend': 10, 'max_budget': 90, 'at': int(time.time()),
                                        'route': {'model': 'gpt-6-astra', 'spend': spend, 'max_budget': 120}}))
            self.assertIn(expected, self.precheck())
        # Rythme : 120 USD sur 7 j font 17,14 USD par 24 h ; 15 + 3 dépasse, 14 + 3 passe.
        for day, expected in ((15, 'IDLE (BUDGET : rythme de la route gpt-6-astra : 15.00 USD sur 24 h, +3 pour la passe > 17.14'),
                              (14, 'FIRE (aucune passe à vide')):
            path.write_text(json.dumps({'spend': 10, 'max_budget': 90, 'at': int(time.time()),
                                        'route': {'model': 'gpt-6-astra', 'spend': 60, 'max_budget': 120, 'spend_24h': day}}))
            self.assertIn(expected, self.precheck())
        # 24/12 : plafond glissant dépassé mais route servie depuis 24 h : seul le rythme décide.
        path.write_text(json.dumps({'spend': 10, 'max_budget': 90, 'at': int(time.time()),
                                    'route': {'model': 'gpt-6-astra', 'spend': 200, 'max_budget': 120, 'spend_24h': 5}}))
        self.assertIn('FIRE (aucune passe à vide', self.precheck())
        # Route sans budget de clé : la garde de route vaut quand même.
        path.write_text(json.dumps({'at': int(time.time()), 'route': {'model': 'gpt-6-astra', 'spend': 130, 'max_budget': 120}}))
        self.assertIn('route gpt-6-astra épuisée', self.precheck())

    def sandbox(self, name, age=3600):
        clone = Path(self.env['PASS_TRIAGE_SANDBOXES'])/name/'workspace'/self.repo
        clone.parent.mkdir(parents=True)
        self.git(clone.parent, 'clone', '-q', str(self.fake/'origin.git'), self.repo)
        self.git(clone, 'checkout', '-qb', 'openclaw/roadmap-pass-20261221')
        return clone

    def age(self, clone, seconds):
        old = time.time() - seconds
        for p in (clone/'.git/index', clone/'.git/HEAD'):
            os.utime(p, (old, old))

    def remote_branches(self):
        return self.git(self.fake/'origin.git', 'branch', '--list', 'openclaw/backup/*').split()

    def test_salvage_pushes_interrupted_work_once_and_refuses_secrets(self):
        # 21/12 : passes coupées (timeout, budget, proxy) avant report ; la purge de 24 h perdait leur travail.
        work = self.sandbox('sb-work')
        (work/'app.js').write_text('const x = 3;\n'); (work/'new.md').write_text('wip\n')
        self.git(work, 'add', 'app.js'); self.git(work, 'commit', '-qm', 'fix: partial')
        (work/'app.js').write_text('const x = 4;\n')  # modification non commitée
        self.age(work, 3600)
        fresh = self.sandbox('sb-running'); (fresh/'app.js').write_text('const x = 5;\n')  # passe en cours
        secret = self.sandbox('sb-secret'); (secret/'conf.py').write_text('T = "ghp_' + 'a' * 36 + '"\n'); self.age(secret, 3600)
        out = self.run_triage('salvage')
        self.assertIn('SAUVEGARDE : travail non publié poussé sur origin/openclaw/backup/salvage/roadmap-pass-20261221-', out)
        # Le refus nomme le fichier (à reprendre à la main), jamais la ligne du secret.
        self.assertIn('SAUVEGARDE_REFUSÉE : sb-secret (motif de secret dans conf.py)', out)
        self.assertNotIn('ghp_', out)
        [branch] = [b for b in self.remote_branches() if b.startswith('openclaw/backup/salvage/')]
        tree = self.git(self.fake/'origin.git', 'show', f'{branch}:app.js')
        self.assertEqual(tree, 'const x = 4;')
        self.assertEqual(self.git(self.fake/'origin.git', 'show', f'{branch}:new.md'), 'wip')
        self.assertEqual(self.git(work, 'status', '--porcelain'), 'M app.js\n?? new.md'.replace('\n', '\n'))
        self.assertEqual(self.run_triage('salvage').strip(), 'SAUVEGARDE_REFUSÉE : sb-secret (motif de secret dans conf.py)')
        # 22/12 : le pré-triage suivant (une autre heure) ne pousse pas une copie du même arbre.
        (work/'.git/pass-triage-salvaged').unlink(); self.age(work, 3600)  # `git status` ci-dessus a rafraîchi l'index
        self.env.update(GIT_AUTHOR_DATE='2030-01-01T00:00:00Z', GIT_COMMITTER_DATE='2030-01-01T00:00:00Z')
        self.run_triage('salvage')
        self.assertEqual([branch], [b for b in self.remote_branches() if b.startswith('openclaw/backup/salvage/')])
        # Sandbox propre dont le commit est déjà sur origin : ni commit vide, ni copie.
        done = self.sandbox('sb-done'); (done/'d.md').write_text('d\n'); self.git(done, 'add', '.')
        self.git(done, 'commit', '-qm', 'docs: d'); self.git(done, 'push', '-q', 'origin', 'HEAD:refs/heads/openclaw/backup/d')
        self.age(done, 3600); self.run_triage('salvage')
        self.assertEqual([branch], [b for b in self.remote_branches() if b.startswith('openclaw/backup/salvage/')])
        # Propre mais jamais poussé : la sauvegarde est le commit lui-même, pas un commit vide au-dessus.
        lone = self.sandbox('sb-lone'); (lone/'l.md').write_text('l\n'); self.git(lone, 'add', '.')
        self.git(lone, 'commit', '-qm', 'docs: l'); self.age(lone, 3600); self.run_triage('salvage')
        head = self.git(lone, 'rev-parse', 'HEAD')
        self.assertIn(f'openclaw/backup/salvage/roadmap-pass-20261221-{head[:8]}', self.remote_branches())

    def write_spec(self, ref, extra=''):
        spec = self.clone/'openspec/specs/x/spec.md'; spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text('# x\n\n## Purpose\nContrat de x.\n\n## Requirements\n\n### Requirement: x passe\n'
                        f'Le système SHALL passer.\n\n#### Scenario: cas nominal\n- **WHEN** on lance `{ref}`\n- **THEN** il passe\n')
        self.git(self.clone, 'add', '.'); self.git(self.clone, 'commit', '-qm', 'docs(openspec): spec x' + extra)

    def test_openspec_pass_turns_an_uncited_test_into_a_spec(self):
        # 20/12 (propriétaire) : tirer des specs OpenSpec vérifiables des tests existants.
        out = self.run_triage('spec-start')
        self.assertIn('ITEM : OPENSPEC : capacité `x` ← `tests/test_x.py`', out)
        self.assertIn('openclaw/openspec-pass-', self.git(self.clone, 'branch', '--show-current'))
        self.write_spec('tests/test_x.py::test_x')
        out = self.run_triage('check'); self.assertIn('OPENSPEC : capacité `x` ← `unit-tests/x.test.mjs`', out)
        out = self.run_triage('report')
        self.assertNotIn('SPEC_', out); self.assertNotIn('DOC_SEULE', out); self.assertIn('PUBLICATION_AUTORISÉE', out)

    def test_openspec_pass_refuses_what_strict_validation_rejects(self):
        # 21-22/12 : specs acceptées par le moteur, 30 erreurs à `openspec validate --strict` (adcdfffe, 325f37b9).
        self.run_triage('spec-start')
        spec = self.clone/'openspec/specs/x/spec.md'; spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text('# x\n\n## Purpose\nContrat.\n\n## Requirements\n\n### Requirement: x passe\n'
                        '#### Scenario:\n- Le test passe.\n- Test référent : `tests/test_x.py::test_x`\n')
        self.git(self.clone, 'add', '.'); self.git(self.clone, 'commit', '-qm', 'docs(openspec): spec x')
        self.run_triage('check'); out = self.run_triage('report')
        self.assertIn('exigence « x passe » sans SHALL ni MUST', out)
        self.assertIn('scénario « sans nom » sans nom ou sans **WHEN**/**THEN**', out)
        self.assertNotIn('PUBLICATION_AUTORISÉE', out)

    def test_openspec_commits_are_not_documentary_noise(self):
        # #105 refuse plus de 2 commits de documentation seule ; une passe OpenSpec n'écrit que des specs.
        self.run_triage('spec-start')
        for i in range(3):
            self.write_spec('tests/test_x.py::test_x', f' {i}')
            (self.clone/'openspec/specs/x/spec.md').write_text((self.clone/'openspec/specs/x/spec.md').read_text() + f'\n<!-- {i} -->\n')
            self.git(self.clone, 'commit', '-qam', f'docs(openspec): retouche {i}')
        self.run_triage('check'); out = self.run_triage('report')
        self.assertNotIn('COMMITS_DOCUMENTAIRES', out); self.assertIn('PUBLICATION_AUTORISÉE', out)
        # Négatif : la même série dans une passe roadmap reste du bruit documentaire.
        self.assertIn('COMMITS_DOCUMENTAIRES', self.roadmap_doc_noise())

    def roadmap_doc_noise(self):
        self.git(self.clone, 'switch', '-q', 'master')
        shutil.rmtree(self.ws/'triage')
        self.run_triage('start')
        for i in range(3):
            (self.clone/f'docs/n{i}.md').write_text('n\n'); self.git(self.clone, 'add', '.')
            self.git(self.clone, 'commit', '-qm', f'docs: note {i}')
        self.run_triage('check')
        return self.run_triage('report')

    def test_openspec_scenario_must_cite_an_existing_test_and_stay_in_scope(self):
        self.run_triage('spec-start')
        self.write_spec('tests/test_x.py::test_absent')
        (self.clone/'app.js').write_text('const x = 9;\n'); self.git(self.clone, 'commit', '-qam', 'fix: hors périmètre')
        self.run_triage('check'); out = self.run_triage('report')
        self.assertIn('SPEC_TEST_INCONNU', out); self.assertIn('HORS_PÉRIMÈTRE_OPENSPEC : app.js', out)
        self.assertNotIn('PUBLICATION_AUTORISÉE', out)

    def test_a_pass_iterates_on_the_same_branch_within_the_bound(self):
        # 16/12 : après un check PASS, l'item suivant vient dans la même passe et la même PR.
        self.data(runs=[self.ci('failure')], logs={'1': 'error: build failed'})
        self.assertIn('ITEM : CI_ROUGE', self.run_triage('start'))
        self.commit(); out = self.run_triage('check')
        self.assertIn('ITEM SUIVANT (itération 1/5) : ROADMAP', out)
        # La CI master traitée par le commit prouvé n'est pas réimposée ; même SHA, même itération.
        self.assertNotIn('ITEM SUIVANT (itération 1/5) : CI_ROUGE', out)
        self.assertIn('itération 1/5', self.run_triage('check'))
        (self.clone/'app.js').write_text('const x = 4;\n'); self.git(self.clone, 'commit', '-qam', 'refactor: x')
        self.assertIn('ITEM SUIVANT (itération 2/5)', self.run_triage('check'))
        out = self.run_triage('report')
        self.assertIn('Itérations : 2/5 | CI_ROUGE', out); self.assertIn('ITEM : CI_ROUGE', out)
        # Identité stable de la passe et issue de chaque item.
        st = json.loads((self.ws/'triage'/self.repo/'state.json').read_text())
        self.assertEqual(st['pass_id'], f"{self.repo}-{st['today']}-{st['start_head'][:7]}")
        self.assertIn(f"PASS_ID : {st['pass_id']} | CI_ROUGE → commit ; ROADMAP → commit", out)
        self.assertEqual([i['sha'] for i in st['issued']], st['iterations'])
        # État publié pour la Workstation : mêmes items, sans leur texte.
        raw = (Path(self.env['PASS_TRIAGE_STATE'])/self.repo/'passes.jsonl').read_text()
        public = json.loads(raw)
        self.assertEqual((public['pass_id'], public['gate']), (st['pass_id'], 'PASS'))
        self.assertEqual([(i['prefix'], i['outcome']) for i in public['items']], [('CI_ROUGE', 'commit'), ('ROADMAP', 'commit')])
        self.assertNotIn(str(self.ws), raw)
        self.assertTrue(all(st['started'] <= i['started'] <= i['ended'] for i in st['issued']))
        with unittest.mock.patch.object(triage, 'ITERATIONS', 2):
            tdir = self.ws/'triage'/self.repo
            chk = json.loads((tdir/'state.json').read_text())
            proof = {'status': 'PASS', 'sha': self.git(self.clone, 'rev-parse', 'HEAD')}
            self.assertIn('ITEM SUIVANT : aucun (2/2 itérations', triage.iterate(self.repo, self.clone, tdir, proof))
            self.assertEqual(json.loads((tdir/'state.json').read_text())['iterations'], chk['iterations'])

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

    @unittest.skipUnless(shutil.which('node'), 'requires the locally installed Node executable')
    def test_spec_reporter_failure_is_replayed_by_test_name(self):
        self.site()
        node = shutil.which('node')
        (self.bin/'node').write_text(f'#!/bin/sh\nexec "{node}" "$@"\n')
        path = self.src/'unit-tests/x.test.mjs'
        code = "import {test} from 'node:test'; import assert from 'node:assert/strict'; test('red contract', () => assert.equal(%d, 3));\n"
        path.write_text(code % 2)
        self.git(self.src, 'commit', '-qam', 'fixture: real Node red')
        self.git(self.src, 'push', str(self.fake/'origin.git'), 'master')
        self.sha = self.git(self.src, 'rev-parse', 'HEAD')
        self.data(runs=[self.ci('failure')], logs={'1': '✖ red contract (4.15289ms)'})
        self.assertIn('ROUGE sur la branche', self.run_triage('start'))
        path = self.clone/'unit-tests/x.test.mjs'
        path.write_text(code % 3)
        self.git(self.clone, 'commit', '-qam', 'fixture: real Node green')
        self.assertIn(': VERT sur la branche', self.run_triage('check'))
        path.write_text("import {test} from 'node:test'; test('autre', () => {});\n")
        self.git(self.clone, 'commit', '-qam', 'fixture: test supprimé')
        self.assertIn('NON_VÉRIFIÉ sur la branche', self.run_triage('check'))

if __name__=='__main__': unittest.main()
