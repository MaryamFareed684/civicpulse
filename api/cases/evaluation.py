"""Measure the merge logic against planted duplicate groups (Week 2, task 5)."""
from collections import defaultdict
from itertools import combinations
from typing import Dict, Optional


def evaluate(group_of: Dict[str, Optional[str]], case_of: Dict[str, Optional[str]]) -> dict:
    """group_of: report id -> planted group name (None if the report belongs to no group)
    case_of:  report id -> case id it ended up in (None if not in a case)."""
    members = defaultdict(set)
    for rid, g in group_of.items():
        if g:
            members[g].add(rid)

    cases = defaultdict(set)
    for rid, c in case_of.items():
        if c:
            cases[c].add(rid)

    correct, split, wrong_groups = [], [], []
    for g, ids in members.items():
        used = {case_of.get(r) for r in ids}
        if None in used or len(used) > 1:
            split.append(g)  # a member is in no case, or the group is spread over several cases
        else:
            case_ids = cases[next(iter(used))]
            if case_ids == ids:
                correct.append(g)
            else:
                wrong_groups.append(g)  # the whole group is together but with outsiders

    wrong_cases = []  # cases that mix reports that should not be together
    for c, ids in cases.items():
        labels = {group_of.get(r) for r in ids}
        if len(ids) > 1 and (len(labels) > 1 or None in labels):
            wrong_cases.append({"case": c, "reports": len(ids),
                                "groups": sorted(x for x in labels if x), "has_ungrouped": None in labels})

    true_pairs = {p for ids in members.values() for p in combinations(sorted(ids), 2)}
    pred_pairs = {p for ids in cases.values() for p in combinations(sorted(ids), 2)}
    tp, fp, fn = len(true_pairs & pred_pairs), len(pred_pairs - true_pairs), len(true_pairs - pred_pairs)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    return {
        "groups": len(members), "correct": sorted(correct), "split": sorted(split),
        "group_with_outsiders": sorted(wrong_groups), "wrong_merges": wrong_cases,
        "pairs": {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall},
        "cases_total": len(cases), "reports_total": len(group_of),
    }
