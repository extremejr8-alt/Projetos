import json
from ram_guardian.process_management import *

def record(pid=10,start=20,**kw): return ProcessRecord(ProcessIdentity(pid,start),**kw)
def test_inventory_and_identity(tmp_path):
    p=tmp_path/'10'; p.mkdir()
    fields=['S','1','1','1','1','1','1','1','1','1','1','3','4','0','0','1','0','1','0','20','100','2']
    (p/'stat').write_text('10 (worker) '+ ' '.join(fields))
    r=ProcessInventory(tmp_path,page_size=4096).scan()[0]
    assert r.identity == ProcessIdentity(10,20) and r.rss_bytes == 8192

def test_inaccessible_is_insufficient(tmp_path):
    p=tmp_path/'11'; p.mkdir(); (p/'stat').write_text('bad')
    r=ProcessInventory(tmp_path).scan()[0]; assert not r.accessible
    assert PolicyEngine({},{}).decide(r)['result']=='INSUFFICIENT_EVIDENCE'

def test_pid_reuse_denied(tmp_path):
    target=record(7,1,name='x'); inv=type('I',(),{'scan':lambda s:[record(7,2,name='x')]})()
    d=ProcessExecutor(PolicyEngine({},{}),AuditLog(tmp_path/'a')).terminate(target,inv)
    assert d['result']=='DENY' and 'identity' in d['reason']

def test_categories_and_decisions():
    p=PolicyEngine({'processes':['safe'],'system_critical':['init']},{'processes':[{'pid':3,'name':'ok','starttime_jiffies':3,'actions':['SIGTERM']}]},own_pid=99)
    assert p.classify(record(99,1,name='self')).category=='RAM_GUARDIAN'
    assert p.classify(record(name='safe')).category=='PROTECTED'
    assert p.classify(record(name='init')).category=='SYSTEM_CRITICAL'
    assert p.classify(record(name='child'),[Dependency(ProcessIdentity(10,20),ProcessIdentity(1,1),'parent-child','UNRESOLVED',('x',))]).category=='DEPENDENCY'
    assert p.decide(p.classify(record(name='unknown')),())['result']=='DENY'
    ok=p.classify(record(3,3,name='ok')); assert ok.category=='AUTHORIZED'; assert p.decide(ok)['result']=='ALLOW'

def test_audit_report_and_dry_run(tmp_path):
    audit=AuditLog(tmp_path/'audit.jsonl'); r=record(name='x',category='CANDIDATE'); inv=type('I',(),{'scan':lambda s:[r]})()
    d=ProcessExecutor(PolicyEngine({},{}),audit).terminate(r,inv); assert d['result']=='REQUIRE_REVIEW'
    events=[json.loads(x) for x in (tmp_path/'audit.jsonl').read_text().splitlines()]; assert [e['event'] for e in events]==['policy_decision','action_result']
    jp,tp=ReportWriter(tmp_path/'reports').write([r],[],'test'); assert jp.exists() and tp.exists(); assert json.loads(jp.read_text())['counts']['total']==1

def test_authorization_requires_pid():
    p=PolicyEngine({}, {'processes':[{'pid':2,'name':'x','starttime_jiffies':3,'actions':['SIGTERM']}]})
    assert p.decide(p.classify(ProcessRecord(ProcessIdentity(1,3),name='x')))['result']=='REQUIRE_REVIEW'

def test_partial_inventory_blocks_executor(tmp_path):
    r=ProcessRecord(ProcessIdentity(1,2),name='x',category='AUTHORIZED')
    class I:
        scan_status='partial'; scan_errors=['permission']
        def scan(self): return [r]
    d=ProcessExecutor(PolicyEngine({},{}),AuditLog(tmp_path/'a')).terminate(r,I())
    assert d['result']=='INSUFFICIENT_EVIDENCE'
