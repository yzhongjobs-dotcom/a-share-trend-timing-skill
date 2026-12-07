import unittest
from acceleration06 import acceleration, impulse, max_ordered_drawdown


class Fixture:
    def __init__(self):
        self.c = [100. + .10 * i for i in range(67)]

    def atr(self, i):
        return 1.

    def ma(self, w, i):
        return sum(self.c[i-w+1:i+1]) / w


class TestAcceleration(unittest.TestCase):
    def test_rolling_peak_must_precede_low(self):
        self.assertEqual(max_ordered_drawdown([2, 3, 4]), 0.)
        self.assertEqual(max_ordered_drawdown([2, 4, 3, 5]), 1.)

    def test_first_cross_and_distinct_causal_bars(self):
        x = Fixture()
        x.c[65] += 1.5
        self.assertIsNone(acceleration(x, 64))
        self.assertAlmostEqual(impulse(x, 64), 0.)
        self.assertAlmostEqual(impulse(x, 65), 1.125)
        self.assertTrue(acceleration(x, 65).eligible)
        x.c[66] += 2
        self.assertTrue(acceleration(x, 65).eligible)
        self.assertFalse(acceleration(x, 66).eligible)

    def test_prior_impulse_scale_ends_two_bars_back(self):
        x = Fixture()
        x.c[64] += .60
        x.c[65] += 1.6
        x.atr = lambda i: .40 if i == 63 else 1.0
        self.assertGreater(impulse(x, 64), 1.)
        self.assertGreater(impulse(x, 65), 1.)
        self.assertFalse(acceleration(x, 65).eligible)

    def test_significant_prior_dip_blocks_signal_even_with_strong_close(self):
        x = Fixture()
        x.c[58] -= 2
        x.c[65] += 2
        f = acceleration(x, 65)
        self.assertGreater(f.prior_drawdown_atr, 1.5)
        self.assertGreater(f.impulse, 1.)
        self.assertFalse(f.eligible)

    def test_zero_atr_fails_closed(self):
        x = Fixture()
        x.c[65] += 2
        x.atr = lambda _: 0.
        self.assertFalse(acceleration(x, 65).eligible)


if __name__ == "__main__":
    unittest.main()
