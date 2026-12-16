import json
import unittest

import network_results as nr
import network_study as study
import scoring


def synthetic():
    return [dict(p, review="", build=study.BUILD, shots=118, hits=118, head_hits=118,
                 below_cutoff_records=0, any_damage_events=118) for p in study.design()]


def baseline():
    fixed = {m: {"points": 80, "points_range": [78, 82]} for m in scoring.METRICS}
    return dict(scoring={"spec": study.study_spec()}, exported="synthetic",
                metrics_by_netcode={p["key"]: fixed for p in study.lineup()})


class NetworkResults(unittest.TestCase):
    def test_incomplete_or_flagged_data_blocks_scoring(self):
        rows = synthetic()
        for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], review="motion"), *rows[1:]],
                    [dict(rows[0], hits=119), *rows[1:]], [dict(rows[0], draw=3), *rows[1:]]):
            with self.assertRaises(ValueError):
                nr.observations(bad)

    def test_pooled_denominator_and_partial_damage(self):
        a = dict(shots=100, hits=40, head_hits=30, below_cutoff_records=10, any_damage_events=49)
        b = dict(shots=120, hits=80, head_hits=15, below_cutoff_records=1, any_damage_events=81)
        e = nr.entry([a, b], [0, 1], True, detail=True)
        self.assertAlmostEqual(e["unreg"], 100 * 100 / 220)
        self.assertAlmostEqual(e["hl"], 100 * 175 / 220)
        self.assertEqual(e["below_cutoff_records"], 11)
        self.assertEqual(e["any_damage_events"], 130)

    def test_constant_rates_retain_finite_count_uncertainty(self):
        out = nr.summarize(synthetic(), baseline(), samples=10)
        n = out["network"]["stock"]
        self.assertEqual(n["bootstrap"], [100, 100])
        self.assertLess(n["points_range"][0], 100)
        self.assertEqual(n["inbound"]["in-head-sym"]["shots"], 472)
        self.assertEqual(out["rankings"]["equal"][0]["score"], 84)
        self.assertAlmostEqual(out["rankings"]["editorial"][0]["score"], 80 + 40 / 9)
        self.assertTrue(all(r["first_share"] == 1 for r in out["rankings"]["equal"]))

    def test_matching_preserves_identical_package_differences(self):
        rows = synthetic()
        for r in rows:
            r["hits"] = r["head_hits"] = r["any_damage_events"] = 118 - 6 * r["draw"]
        out = nr.summarize(rows, baseline(), samples=80)
        for preset, rows in out["rankings"].items():
            low, high = rows[0]["network_only_range"]
            self.assertLess(low, high)
            self.assertTrue(all(r["rank_range"] == [1, 1] for r in rows))
            self.assertEqual(len(out["differences"][preset]), 78)
            self.assertTrue(all(r["network_only_range"] == [0, 0] for r in out["differences"][preset]))

    def test_preset_labels_do_not_count_as_a_scoring_change(self):
        spec = scoring.load()
        renamed = json.loads(json.dumps(spec))
        for cfg in renamed["presets"].values():
            cfg["label"] = "renamed"
        self.assertEqual(nr.unlabelled(spec), nr.unlabelled(renamed))
        renamed["presets"]["editorial"]["weights"]["net"] += 1
        self.assertNotEqual(nr.unlabelled(spec), nr.unlabelled(renamed))

    def test_replay_uses_the_studys_network_scale(self):
        moved = baseline()
        moved["scoring"]["spec"]["metrics"]["net"]["components"]["inbound"]["scale"]["zero_at"] += 1
        with self.assertRaisesRegex(ValueError, "frozen with"):
            nr.summarize(synthetic(), moved, samples=10)

    def test_nearest_rank(self):
        self.assertEqual(nr.interval(range(1, 20001)), [500, 19500])

    def test_scoring_includes_connection_spread_without_narrowing_wilson(self):
        group = nr.observations(synthetic())["stock"]
        ing, hp = nr.inputs(group, [nr.DRAWS] * 4, detail=True)
        ing["cal7"] = {"bootstrap": [75, 100]}
        self.assertEqual(scoring.network(ing, hp, scoring.load())["points_range"], [75, 100])
        ing["cal7"]["bootstrap"] = [100, 100]
        self.assertLess(scoring.network(ing, hp, scoring.load())["points_range"][0], 100)
