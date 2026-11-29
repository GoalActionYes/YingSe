"""Regression checks for partial correspondence and its matched-support control."""

import unittest

import numpy as np

from probe_partial_semantic_color import assign, confidence


class MatchTests(unittest.TestCase):
    def test_partial_matching_finds_the_better_global_assignment(self):
        similarity = np.array([[.92, .91], [.90, .59], [.30, .39]])
        shared, limited = assign(similarity)
        np.testing.assert_array_equal(shared, [0, 0, -1])
        np.testing.assert_array_equal(limited, [1, 0, -1])

    def test_at_or_below_threshold_cannot_create_support(self):
        similarity = np.array([[.65, .41], [.63, .65]])
        for assignment in assign(similarity):
            np.testing.assert_array_equal(assignment, [-1, -1])
            np.testing.assert_array_equal(confidence(similarity, assignment), [0, 0])

    def test_single_reference_has_at_most_one_supported_target(self):
        similarity = np.array([[.81], [.85], [.77]])
        shared, limited = assign(similarity)
        np.testing.assert_array_equal(shared, [0, 0, 0])
        np.testing.assert_array_equal(limited, [-1, 0, -1])
        np.testing.assert_allclose(confidence(similarity, limited), [0, 1, 0])

    def test_invalid_similarities_are_rejected(self):
        for matrix in (np.empty((0, 3)), np.array([[np.nan]]), np.arange(4)):
            with self.subTest(matrix=matrix), self.assertRaises(ValueError):
                assign(matrix)


if __name__ == "__main__":
    unittest.main()
