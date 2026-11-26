from editions.snapshots import find_candidate, get_release
from practice.records import insert_session


class UnknownRelease(LookupError):
    pass


class CandidateOutsideRelease(ValueError):
    pass


def open_practice(connection, release_id, specimen_id):
    release = get_release(connection, release_id)
    if release is None:
        raise UnknownRelease('找不到该发行版。')
    if find_candidate(release, specimen_id) is None:
        raise CandidateOutsideRelease('该试件不在所选发行版的候选中。')
    return insert_session(connection, release.id, specimen_id)
