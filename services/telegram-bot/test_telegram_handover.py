"""Readiness gates cannot lose an awaiting-confirm capability or bypass settling."""
import handover
import pytest


def counts(**changes):
    return {'matched_drafts':6,'live_unsubmitted':0,'recent_changes':0,'submitted_drafts':6,**changes}


def test_completed_drafts_do_not_require_exporting_their_capabilities():
    result=handover.evaluate(counts(),predecessor_frozen=True,frozen_seconds=75)
    assert result['ready'] and result['counts']['submitted_drafts']==6


@pytest.mark.parametrize('changes,reason', [
    ({'live_unsubmitted':1},'LIVE_DRAFTS_REQUIRE_PREDECESSOR'),
    ({'recent_changes':1},'RECENT_OPERATIONS_REQUIRE_RECHECK'),
    ({'matched_drafts':-1},'INVALID_READINESS_AGGREGATE'),
    ({'live_unsubmitted':'0'},'INVALID_READINESS_AGGREGATE'),
])
def test_unfinished_or_unknown_operations_block_handover(changes,reason):
    result=handover.evaluate(counts(**changes),predecessor_frozen=True,frozen_seconds=90)
    assert not result['ready'] and reason in result['reasons']


def test_process_inactivity_alone_does_not_prove_a_safe_checkpoint():
    result=handover.evaluate(counts(),predecessor_frozen=False,frozen_seconds=90)
    assert not result['ready'] and 'PREDECESSOR_NOT_FROZEN' in result['reasons']
    result=handover.evaluate(counts(),predecessor_frozen=True,frozen_seconds=74.9)
    assert not result['ready'] and 'INFLIGHT_GRACE_NOT_ELAPSED' in result['reasons']


def test_probe_is_read_only_and_scoped_to_legacy_and_current_telegram_keys():
    class DB:
        def __init__(self):self.calls=[]
        def execute(self,query,params=None):
            self.calls.append((query,params))
            return self
        def fetchone(self):return (6,0,0,6)
    db=DB()
    assert handover.read_aggregate(db)==counts()
    assert db.calls[0]==('SET TRANSACTION READ ONLY',None)
    query,params=db.calls[1]
    assert "'APP:telegram-%%'" in query and "'TELEGRAM:telegram-%%'" in query
    assert "status NOT IN ('SUBMITTED','EXPIRED')" in query
    assert 'expires_at>now()' in query and 'updated_at>now()' in query
    assert params==(180,)


@pytest.mark.parametrize('elapsed',[float('nan'),float('inf'),-1,None])
def test_invalid_elapsed_time_never_authorizes_cutover(elapsed):
    assert not handover.evaluate(counts(),predecessor_frozen=True,frozen_seconds=elapsed)['ready']
