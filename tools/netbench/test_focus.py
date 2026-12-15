import collections
import unittest

import focus
import wide


def conn(slug, draw, instance, hits, shots=118, review=""):
    return dict(slug=slug, draw=draw, bench_instance=instance, shots=shots, hits=hits, head_hits=hits, review=review)


class FocusStudy(unittest.TestCase):
    def test_each_cell_crosses_draws_and_instances_twice(self):
        plan = list(focus.design())
        self.assertEqual(len({r["label"] for r in plan}), 64)
        used = {v for study in (wide.SEEDS, focus.SEEDS) for seeds in study for v in seeds}
        self.assertEqual(len(used), 32)   # fresh seeds, none shared with the wide study
        cells = collections.Counter((r["slug"], r["aim"], r["draw"], r["bench_instance"]) for r in plan)
        self.assertEqual(len(cells), 32)
        self.assertEqual(set(cells.values()), {2})
        self.assertEqual({(s, a) for s, a, _, _ in cells}, {("hexed", "head"), ("stock", "body")})
        waves = collections.defaultdict(list)
        for r in plan:
            waves[r["wave"]].append(r)
            self.assertEqual(r["network"], "asymmetric")
            self.assertTrue(r["netem"].startswith(wide.OUTBOUND) and r["netem_in"].startswith(wide.INBOUND))
        self.assertEqual(len(waves), 16)
        for rows in waves.values():
            self.assertEqual({r["bench_instance"] for r in rows}, {1, 2, 3, 4})
            self.assertEqual(collections.Counter(r["slug"] for r in rows), {"hexed": 2, "stock": 2})
            self.assertEqual(len({r["draw"] for r in rows}), 4)

    def test_launch_guard_accepts_only_the_plan(self):
        for row in focus.design():
            args = [str(row[k]) for k in ("label", "mode", "aim", "netem", "seed", "pu")]
            env = {k.upper(): str(v) for k, v in row.items()}
            wide.check_launch(args, env)
            with self.assertRaises(ValueError):
                wide.check_launch(args, env | {"NETEM_IN": "none"})
            with self.assertRaises(ValueError):
                wide.check_launch(args[:2] + ["body" if row["aim"] == "head" else "head"] + args[3:], env)

    def rows(self, rate):
        return [conn(slug, d, i, rate(slug, d, i, rep)) for slug in ("hexed", "stock")
                for d in range(1, 5) for i in range(1, 5) for rep in range(2)]

    def test_identical_connections_read_as_noise(self):
        hexed, stock = focus.summarize(self.rows(lambda *_: 59))
        self.assertEqual((hexed["outcome"], stock["outcome"]), ("head_hits", "hits"))
        self.assertEqual((stock["valid"], stock["events"], stock["pooled_pct"], stock["chi2"]), (32, 3776, 50.0, 0.0))
        self.assertEqual(stock["binomial_sd_pp"], 4.6)
        self.assertEqual(stock["repeat_pairs"], 16)
        self.assertIn("sampling noise", stock["reading"])

    def test_draw_effect_is_named(self):
        _, stock = focus.summarize(self.rows(lambda slug, d, i, rep: 30 if d == 1 else 70))
        self.assertGreater(stock["chi2"], stock["chi2_limit"])
        self.assertEqual((stock["chi2_instance"], stock["f_instance"], stock["f_draw"]), (0.0, 0.0, ""))
        self.assertEqual(stock["reading"], "more spread than sampling noise: differs by network draw")
        self.assertEqual(stock["repeat_gap_max_pp"], 0.0)

    def test_spread_without_a_factor_names_none(self):
        # alternating repeats: strong spread between connections, identical totals per draw and per instance
        _, stock = focus.summarize(self.rows(lambda slug, d, i, rep: 30 + 40 * rep))
        self.assertGreater(stock["chi2"], stock["chi2_limit"])
        self.assertEqual(stock["reading"], "more spread than sampling noise, not tied to draw or instance")
        self.assertEqual(stock["repeat_gap_max_pp"], round(4000 / 118, 2))

    def test_flagged_connections_are_left_out_and_too_few_is_inconclusive(self):
        rows = self.rows(lambda *_: 59)
        for r in rows[:4]:
            r["review"] = "target reset"
        hexed, _ = focus.summarize(rows)
        self.assertEqual((hexed["planned"], hexed["valid"], hexed["df"]), (32, 28, 27))
        self.assertAlmostEqual(hexed["chi2_limit"], 40.11, delta=0.1)   # table value 40.113
        rows[4]["review"] = "rate"
        self.assertTrue(focus.summarize(rows)[0]["reading"].startswith("inconclusive"))


if __name__ == "__main__":
    unittest.main()
