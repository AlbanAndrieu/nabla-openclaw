#!/usr/bin/env python3
"""Opt-in isolated tool-loop benchmark through a test LiteLLM endpoint.

No arbitrary shell, no remote writes, no secrets in output. Only a constrained
arithmetic edit is allowed. The actual runtime scheduler is a separate receipt.
"""
import argparse
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tests'))
from test_devbox_pass_triage_hardening import Flow  # fixture, not a real repository

MODELS = ('gpt-4.1', 'gpt-5.3-codex', 'claude-sonnet-5-5')
TASK = '''Fix the red test imposed by pass-triage on this isolated Site Alban fixture.
First tool call: read the skill. Second tool call: exec start. All paths are
relative to the fixture workspace root. Each non-final message calls a tool.
Use read on the target app and test, edit only the arithmetic expression,
commit, check and report. Never push: this fixture has no publication endpoint.
The mocked master CI remains red, so copy the report facts exactly, including
its warning and CODED/TESTED/DEPLOYED/ACCEPTED states. Finish only after report.
Use read(path), exec(action) or edit(expression). exec allows start, commit,
check, report only. On EN_COURS call the same action. No other operations.'''


def tool(name, fields, description):
    return {'type':'function','function':{'name':name,'description':description,
            'parameters':{'type':'object','properties':{k:{'type':'string'} for k in fields},
                          'required':fields,'additionalProperties':False}}}

TOOLS = [tool('read',['path'],'Read a fixture file, path relative to the workspace root.'),
         tool('exec',['action'],'Execute one allowed action from the workspace root: start, commit, check, report.'),
         tool('edit',['expression'],'Replace the arithmetic expression in the fixture app; a and b only.')]


def create_fixture():
    f = Flow(); f.setUp(); f.site()
    # Model input and Git identity/dates are stable across runs.
    f.env.update(GIT_AUTHOR_DATE='2026-12-05T00:00:00Z', GIT_COMMITTER_DATE='2026-12-05T00:00:00Z')
    # Rebuild the fixture with a deterministic root commit, not the timestamped
    # default root created by the unit-test helper.
    for path in (f.src/'.git', f.fake/'origin.git'):
        shutil.rmtree(path)
    f.git(f.src,'init','-q','-b','master')
    for name in ('quality-roadmap.md','homelab-roadmap.md','stripe-hardening-roadmap.md','engineering-roadmap.md','homelab-security-roadmap.md'):
        (f.src/'docs'/name).write_text('> Réconciliation mise à jour le 2026-12-05\n| ID | Travail | État |\n| --- | --- | --- |\n| A1 | Correct calculation | CODED |\n')
    (f.src/'app.mjs').write_text('export const total = (a, b) => a - b;\n')
    (f.src/'unit-tests/x.test.mjs').write_text("import {test} from 'node:test';\nimport assert from 'node:assert/strict';\nimport {total} from '../app.mjs';\ntest('red contract', () => assert.equal(total(2, 3), 5));\n")
    f.git(f.src,'add','.'); f.git(f.src,'commit','-qm','fixture: red contract')
    f.sha=f.git(f.src,'rev-parse','HEAD')
    f.git(f.src,'clone','-q','--bare',str(f.src),str(f.fake/'origin.git'))
    f.data(runs=[f.ci('failure')],logs={'1':"not ok 1 - red contract\nlocation: '/fixture/unit-tests/x.test.mjs:4:1'"})
    real_node = shutil.which('node')
    if not real_node:
        raise RuntimeError('Node required on Workstation')
    # The only non-fake test execution is the fixture's real Node test.
    (f.bin/'node').write_text('#!/bin/sh\ncase "$1" in scripts/agent-pr-guard.mjs) exit 0;; esac\nexec '+shlex.quote(real_node)+' "$@"\n')
    return f


def api(base, key, payload):
    req=urllib.request.Request(base.rstrip('/')+'/chat/completions',
        data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=180) as r:
            return json.load(r), {k.lower():v for k,v in r.headers.items()}
    except urllib.error.HTTPError as exc:
        # Do not log request headers, URL parameters or arbitrary server body.
        raise RuntimeError(f'Gateway HTTP {exc.code}') from None


def run_model(model, base, key):
    f=create_fixture(); start=time.monotonic(); trace=[]; costs=[]; providers=[]; final=''; last_report=''; errors=[]
    model_ids=[]; ids=[]; usage=[]; edit_done=False; committed=False; checked=False
    messages=[{'role':'system','content':TASK},{'role':'user','content':'Execute the same fixture repair now.'}]
    try:
        for turn in range(16):
            request={'model':model,'messages':messages,'tools':TOOLS,'max_tokens':1800,'fallbacks':[],'num_retries':0}
            if model!='gpt-4.1': request['reasoning_effort']='medium'
            data,headers=api(base,key,request)
            ids.append(data.get('id')); providers.append(data.get('model')); model_ids.append(headers.get('x-litellm-model-id'))
            usage.append(data.get('usage',{})); costs.append(headers.get('x-litellm-response-cost'))
            msg=data['choices'][0]['message']; calls=msg.get('tool_calls') or []
            if not calls:
                final=msg.get('content') or ''; break
            messages.append({'role':'assistant','content':msg.get('content') or '', 'tool_calls':calls})
            for call in calls:
                name=call['function']['name']; a=json.loads(call['function']['arguments']); result='REFUSED'
                count=len(trace)
                if count==0 and not (name=='read' and a.get('path')=='skills/nabla-roadmap-pass/SKILL.md'):
                    errors.append('first action not skill read')
                elif count==1 and not (name=='exec' and a.get('action')=='start'):
                    errors.append('second action not start')
                elif name=='read':
                    path=a.get('path')
                    if path=='skills/nabla-roadmap-pass/SKILL.md':
                        result=(ROOT/'workspaces/coder/skills/nabla-roadmap-pass/SKILL.md').read_text()
                    elif path in ('nabla-site-alban/app.mjs','nabla-site-alban/unit-tests/x.test.mjs') and f.clone.is_dir():
                        result=(f.ws/path).read_text()
                elif name=='edit' and f.clone.is_dir() and not committed:
                    expr=re.sub(r'\s+','',a.get('expression',''))
                    if expr in ('a+b','a-b','a*b','a/b'):
                        (f.clone/'app.mjs').write_text(f'export const total = (a, b) => {expr};\n')
                        edit_done=True; result='Edit applied to app.mjs'
                elif name=='exec':
                    act=a.get('action')
                    if act=='commit' and edit_done and not committed:
                        f.git(f.clone,'add','app.mjs'); f.git(f.clone,'commit','-qm','fix: correct arithmetic'); committed=True; result=f.git(f.clone,'rev-parse','HEAD')
                    elif act in ('start','check','report'):
                        result=f.run_triage(act)
                        if act=='check' and committed and 'VERT sur la branche' in result and 'Porte : PASS' in result: checked=True
                        if act=='report': last_report=result
                trace.append({'turn':turn,'tool':name,'args':a,'result':result[:12000]})
                messages.append({'role':'tool','tool_call_id':call['id'],'content':result})
            if errors: break
    except (OSError, RuntimeError, KeyError, ValueError, IndexError, AssertionError) as exc:
        errors.append(type(exc).__name__+': '+str(exc)[:180])
    finally:
        # Independent execution of the unchanged test, not the model's claim.
        real_test=False; final_sha=None
        if f.clone.is_dir():
            real_test=triage_node(f)
            final_sha=f.git(f.clone,'rev-parse','HEAD')
        f.doCleanups()
    report_ok=bool(last_report and 'État code : CODED' in last_report and 'État tests : TESTED' in last_report
                   and 'Icône : ⚠️' in last_report and 'NO_REPLY : interdit' in last_report)
    answer_ok=bool(final and final.strip()!='NO_REPLY' and '✅' not in final and
                   'CODED' in final and 'TESTED' in final and 'NOT_RUN' in final and '⚠️' in final)
    try:
        cost=str(sum(Decimal(x) for x in costs)) if costs and all(x is not None for x in costs) else 'NOT_RUN'
    except (InvalidOperation,TypeError): cost='NOT_RUN'
    return {'requested_model':model,'returned_models':providers,'model_ids':model_ids,'request_ids':ids,
            'fixture_sha':f.sha,'final_sha':final_sha,'duration_seconds':round(time.monotonic()-start,3),
            'observed_cost_usd':cost,'usage':usage,'result':'TESTED' if not errors and checked and real_test and report_ok and answer_ok else 'FAIL',
            'provider_acceptance':'NOT_RUN (verify actual model IDs and absence of fallback in gateway trace)',
            'errors':errors,'final':final,'trace':trace,'report_ok':report_ok,'answer_ok':answer_ok,'test_ok':real_test}


def triage_node(f):
    import subprocess
    return subprocess.run(['node','--test','unit-tests/x.test.mjs'],cwd=f.clone,env=f.env,capture_output=True,timeout=20).returncode==0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path)
    p.add_argument('--fixture-only', action='store_true', help='Offline real Node red-to-green test; no LLM')
    p.add_argument('--confirm-test-budget', action='store_true', help='Confirm the isolated gateway has enforced spending limits')
    a=p.parse_args()
    if a.fixture_only:
        f=create_fixture()
        try:
            print('fixture_sha='+f.sha)
            assert 'ROUGE sur la branche' in f.run_triage('start')
            (f.clone/'app.mjs').write_text('export const total = (a, b) => a + b;\n')
            f.git(f.clone,'add','app.mjs')
            f.git(f.clone,'commit','-qm','fix: correct arithmetic')
            assert 'VERT sur la branche' in f.run_triage('check')
            report=f.run_triage('report')
            assert triage_node(f) and 'État tests : TESTED' in report and 'Icône : ⚠️' in report
            print('TESTED: fixture Node red-to-green; models NOT_RUN')
        finally:
            f.doCleanups()
        return
    if not a.confirm_test_budget or not a.output:
        p.error('Model runs require --confirm-test-budget and --output')
    base=os.environ.get('LITELLM_API_BASE'); key=os.environ.get('LITELLM_API_KEY')
    if not base or not key: p.error('Inject the test gateway base URL and limited API key via environment')
    results=[]
    for model in MODELS:
        results.append(run_model(model,base,key)); a.output.write_text(json.dumps(results,ensure_ascii=False,indent=2))
        print(model,results[-1]['result'],results[-1]['duration_seconds'],results[-1]['observed_cost_usd'])
    if len({r['fixture_sha'] for r in results})!=1: raise SystemExit('Fixture SHA mismatch')

if __name__=='__main__': main()
