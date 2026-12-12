"""Build a delivery schedule for two trucks and one loading bay."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping


START = 7 * 60
SLOT = 30
SHIFT = 20
MAX_ORDERS = 8
TRUCKS = (('Truck A', 12), ('Truck B', 8))
PRIORITIES = ('urgent', 'high', 'standard')


def clock(slot: int) -> str:
    minutes = START + slot * SLOT
    return f'{minutes // 60:02}:{minutes % 60:02}'


def slot_at(value: str) -> int:
    if not isinstance(value, str) or len(value) != 5 or value[2] != ':':
        raise ValueError('Enter times as HH:MM in 30-minute intervals.')
    try:
        hours, minutes = map(int, value.split(':'))
    except ValueError as exc:
        raise ValueError('Enter times as HH:MM in 30-minute intervals.') from exc
    elapsed = hours * 60 + minutes - START
    if minutes not in (0, 30) or not 0 <= elapsed <= SHIFT * SLOT:
        raise ValueError('Use 30-minute times between 07:00 and 17:00.')
    return elapsed // SLOT


@dataclass(frozen=True)
class Order:
    code: str
    site: str
    pallets: int
    earliest: int
    latest: int
    travel: int
    priority: str

    @property
    def duration(self) -> int:
        return 2 + 2 * self.travel

    def as_dict(self) -> dict:
        return {
            'code': self.code, 'site': self.site, 'pallets': self.pallets,
            'earliest': clock(self.earliest), 'latest': clock(self.latest),
            'travelMinutes': self.travel * SLOT, 'priority': self.priority,
        }


def read_order(row: Mapping) -> Order:
    if not isinstance(row, dict):
        raise ValueError('Each order must be an object.')
    code, site = row.get('code'), row.get('site')
    if not isinstance(code, str) or not isinstance(site, str) or not code.strip() or not site.strip():
        raise ValueError('Enter an order ID and a site name.')
    if len(code.strip()) > 12 or len(site.strip()) > 60:
        raise ValueError('Use up to 12 characters for the ID and 60 for the site name.')
    pallets = row.get('pallets')
    if type(pallets) is not int or not 1 <= pallets <= 100:
        raise ValueError(f'{code}: enter a whole pallet count from 1 to 100.')
    earliest = slot_at(row.get('earliest'))
    latest = slot_at(row.get('latest'))
    if latest < earliest:
        raise ValueError(f'{code}: the latest arrival precedes the earliest arrival.')
    travel = row.get('travelMinutes')
    if type(travel) is not int or travel not in (30, 60, 90):
        raise ValueError(f'{code}: use 30, 60, or 90 minutes of one-way travel.')
    priority = row.get('priority')
    if priority not in PRIORITIES:
        raise ValueError(f'{code}: choose urgent, high, or standard priority.')
    return Order(code.strip(), site.strip(), pallets, earliest, latest, travel // SLOT, priority)


def read_orders(rows: list) -> tuple[Order, ...]:
    if not isinstance(rows, list) or len(rows) > MAX_ORDERS:
        raise ValueError(f'Use up to {MAX_ORDERS} delivery orders.')
    orders = tuple(read_order(row) for row in rows)
    if len({order.code.casefold() for order in orders}) != len(orders):
        raise ValueError('Each order ID must be unique.')
    return orders


def plan(orders: tuple[Order, ...], active: tuple[bool, bool], baseline: dict) -> dict:
    """Maximize urgent, high and total deliveries, then preserve loads and arrive early."""
    starts = [
        (
            max(0, order.earliest - 1 - order.travel),
            min(SHIFT - order.duration, order.latest - 1 - order.travel),
        )
        for order in orders
    ]
    eligible = [
        tuple(i for i, (_, capacity) in enumerate(TRUCKS) if active[i] and capacity >= order.pallets)
        for order in orders
    ]
    change_targets = tuple(baseline.get(order.code) for order in orders)
    zero = (0, 0, 0, 0, 0)

    def solve(time: int, a: int, b: int, pending: int):
        remaining = 0
        for i, (_, last) in enumerate(starts):
            flag = 1 << i
            if pending & flag and time <= last and eligible[i]:
                remaining |= flag
        if not remaining:
            return zero, ()
        return choose(time, max(time, a), max(time, b), remaining)

    @lru_cache(maxsize=None)
    def choose(time: int, a: int, b: int, pending: int):
        best_score, best_loads = solve(time + 1, a, b, pending)
        for i, order in enumerate(orders):
            if not pending & (1 << i) or not starts[i][0] <= time <= starts[i][1]:
                continue
            for truck in eligible[i]:
                if (a, b)[truck] > time:
                    continue
                finish = time + order.duration
                ready = (finish, b) if truck == 0 else (a, finish)
                score, later = solve(time + 1, *ready, pending ^ (1 << i))
                arrival = time + 1 + order.travel
                candidate = (
                    score[0] + (order.priority == 'urgent'),
                    score[1] + (order.priority == 'high'),
                    score[2] + 1,
                    score[3] + (change_targets[i] == (truck, time)),
                    score[4] - arrival,
                )
                if candidate > best_score:
                    best_score, best_loads = candidate, ((i, truck, time), *later)
        return best_score, best_loads

    _, loads = solve(0, 0, 0, (1 << len(orders)) - 1)
    choose.cache_clear()
    scheduled = []
    for i, truck, time in loads:
        order = orders[i]
        minutes = time + 1 + order.travel
        previous = baseline.get(order.code)
        change = 'Added' if previous is None else 'Kept' if previous == (truck, time) else 'Moved'
        scheduled.append({
            **order.as_dict(), 'truck': truck, 'loadSlot': time, 'arrivalSlot': minutes,
            'returnSlot': time + order.duration, 'load': clock(time), 'arrival': clock(minutes),
            'return': clock(time + order.duration), 'change': change,
        })

    covered = {entry['code'] for entry in scheduled}
    exceptions = []
    for i, order in enumerate(orders):
        if order.code in covered:
            continue
        if not eligible[i]:
            reason = 'No available truck has enough capacity for this load.'
        elif starts[i][0] > starts[i][1]:
            reason = 'The arrival window and round trip cannot fit into the shift.'
        else:
            reason = 'Truck or loading-bay time went to deliveries ranked ahead in this plan.'
        exceptions.append({**order.as_dict(), 'reason': reason, 'wasPlanned': order.code in baseline})
    return {'scheduled': scheduled, 'exceptions': exceptions}


def assignment_key(result: dict) -> dict:
    return {row['code']: (row['truck'], row['loadSlot']) for row in result['scheduled']}


BASE = read_orders([
    {'code': 'YD-101', 'site': 'Mina Logistics Park', 'pallets': 11, 'earliest': '08:30', 'latest': '09:30', 'travelMinutes': 60, 'priority': 'high'},
    {'code': 'YD-102', 'site': 'Creek Residences', 'pallets': 7, 'earliest': '09:00', 'latest': '10:30', 'travelMinutes': 30, 'priority': 'standard'},
    {'code': 'YD-103', 'site': 'West Yard Extension', 'pallets': 10, 'earliest': '12:00', 'latest': '13:30', 'travelMinutes': 60, 'priority': 'standard'},
    {'code': 'YD-104', 'site': 'Harbour Workshop', 'pallets': 8, 'earliest': '11:30', 'latest': '13:00', 'travelMinutes': 60, 'priority': 'high'},
    {'code': 'YD-105', 'site': 'Dune Exchange', 'pallets': 6, 'earliest': '14:00', 'latest': '15:30', 'travelMinutes': 60, 'priority': 'standard'},
    {'code': 'YD-106', 'site': 'North Terminal', 'pallets': 12, 'earliest': '14:00', 'latest': '15:00', 'travelMinutes': 30, 'priority': 'high'},
])
EXTRA = read_order({'code': 'YD-107', 'site': 'Palm Service Yard', 'pallets': 8, 'earliest': '12:30',
                    'latest': '13:00', 'travelMinutes': 60, 'priority': 'urgent'})
BASELINE = assignment_key(plan(BASE, (True, True), {}))
