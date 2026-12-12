import unittest
from dataclasses import replace

from intake import EXAMPLE, checked_fields
from planner import BASE, BASELINE, EXTRA, TRUCKS, assignment_key, plan, read_orders


class DispatchTests(unittest.TestCase):
    def verify_constraints(self, orders, active, result):
        order_by_code = {order.code: order for order in orders}
        load_slots = set()
        available = [0, 0]
        seen = set()
        for trip in result['scheduled']:
            order = order_by_code[trip['code']]
            truck = trip['truck']
            load = trip['loadSlot']
            self.assertNotIn(order.code, seen)
            seen.add(order.code)
            self.assertNotIn(load, load_slots)
            load_slots.add(load)
            self.assertTrue(active[truck])
            self.assertGreaterEqual(TRUCKS[truck][1], order.pallets)
            self.assertGreaterEqual(load, available[truck])
            self.assertEqual(trip['arrivalSlot'], load + 1 + order.travel)
            self.assertLessEqual(order.earliest, trip['arrivalSlot'])
            self.assertLessEqual(trip['arrivalSlot'], order.latest)
            self.assertEqual(trip['returnSlot'], load + order.duration)
            self.assertLessEqual(trip['returnSlot'], 20)
            available[truck] = trip['returnSlot']
        self.assertEqual(seen | {item['code'] for item in result['exceptions']}, set(order_by_code))

    def test_standard_day_keeps_all_six_dispatches(self):
        active = (True, True)
        result = plan(BASE, active, BASELINE)
        self.verify_constraints(BASE, active, result)
        self.assertEqual(assignment_key(result), BASELINE)
        self.assertFalse(result['exceptions'])

    def test_breakdown_flags_three_oversized_loads(self):
        active = (False, True)
        result = plan(BASE, active, BASELINE)
        self.verify_constraints(BASE, active, result)
        self.assertEqual(len(result['scheduled']), 3)
        self.assertEqual({row['code'] for row in result['exceptions']}, {'YD-101', 'YD-103', 'YD-106'})

    def test_urgent_order_gets_a_slot_and_explains_displacement(self):
        orders = (*BASE, EXTRA)
        active = (True, True)
        result = plan(orders, active, BASELINE)
        self.verify_constraints(orders, active, result)
        self.assertIn('YD-107', assignment_key(result))
        self.assertEqual([row['code'] for row in result['exceptions']], ['YD-103'])
        self.assertEqual([row['code'] for row in result['scheduled'] if row['change'] == 'Moved'], ['YD-106'])

    def test_two_trucks_cannot_load_in_same_slot(self):
        first = replace(EXTRA, earliest=3, latest=3)
        second = replace(first, code='YD-108', priority='standard')
        result = plan((first, second), (True, True), {})
        self.verify_constraints((first, second), (True, True), result)
        self.assertEqual(list(assignment_key(result)), [first.code])

    def test_round_trip_must_finish_by_shift_close(self):
        late = replace(EXTRA, earliest=18, latest=19)
        result = plan((late,), (True, True), {})
        self.assertFalse(result['scheduled'])
        self.assertIn('round trip', result['exceptions'][0]['reason'])

    def test_duplicate_ids_are_rejected_case_insensitively(self):
        row = BASE[0].as_dict()
        with self.assertRaisesRegex(ValueError, 'unique'):
            read_orders([row, {**row, 'code': row['code'].lower()}])

    def test_ai_draft_holds_unverified_values(self):
        candidate = {'site': 'Palm Service Yard', 'pallets': 8, 'earliest': '12:30', 'latest': '13:00',
                     'travelMinutes': 60, 'priority': 'urgent'}
        self.assertEqual(checked_fields(candidate, EXAMPLE), (candidate, []))
        altered = {**candidate, 'pallets': 9, 'earliest': '13:00', 'latest': '12:30'}
        fields, missing = checked_fields(altered, EXAMPLE)
        self.assertEqual(fields, {k: v for k, v in candidate.items() if k not in missing})
        self.assertEqual(missing, ['pallets', 'earliest', 'latest'])


if __name__ == '__main__':
    unittest.main()
