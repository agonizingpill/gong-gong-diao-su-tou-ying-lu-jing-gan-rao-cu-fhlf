from copy import deepcopy
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select

from core.records import get, need
from domain.retest_orders_model import retest_batches, retest_orders
from domain.sculpture_bands_model import sculpture_bands
from domain.shadow_plans_model import shadow_plans
from domain.sight_cells_model import sight_cells


# 测试台可直接替换此函数，以确定性地图验证派单规则。
calculate = None


def _calculator():
    global calculate
    if calculate is not None:
        return calculate

    from domain.learning import calculate as spectral_calculate

    calculate = spectral_calculate
    return calculate


def _data_value(data, *names, default=None):
    """同时兼容 Pydantic 结构、dict、SimpleNamespace 和测试台自定义 Form。"""
    getter = getattr(data, 'value', None)
    if callable(getter):
        try:
            return getter(*names, default=default)
        except TypeError:
            pass

    if isinstance(data, dict):
        source = data
    else:
        try:
            source = data.model_dump()
        except Exception:
            source = getattr(data, '__dict__', {})

    for name in names:
        value = None
        if isinstance(source, dict):
            value = source.get(name)
        if value is None:
            value = getattr(data, name, None)
        if value is not None and value != '':
            return value
    return default


def _normalize_ratio(value):
    if value is None:
        return None
    number = float(value)
    # 现场表单可能填 5 表示 5 个百分点；领域存储仍使用 0..1 面积比。
    if number > 1:
        number = number / 100.0
    need(0 <= number <= 1, '面积比须在 0 到 1')
    return number


def normalize_margin(value):
    margin = _normalize_ratio(value)
    need(margin is not None and margin >= 0, '请填写误差幅度')
    return round(margin, 6)


def _clusters_value(data):
    value = _data_value(data,'clusters', 'cluster_count', 'groups', 'lamp_groups', 'light_groups')
    if value is None:
        value = 3
    value = int(value)
    need(2 <= value <= 4, '灯组数量须在 2 到 4 组')
    return value


def _quota_value(data):
    value = _data_value(data,'quota', 'slots', 'total_slots', 'quota_total', 'limit', default=3)
    value = int(value)
    need(0 <= value <= 100000, '名额须为非负整数')
    return value


def _ensure_memory_buckets(conn):
    """兼容旧版内存测试台：它不会自动为新 Table 初始化 store 列表。"""
    store = getattr(conn, 'store', None)
    if isinstance(store, dict):
        store.setdefault(retest_batches.name, [])
        store.setdefault(retest_orders.name, [])


def _all_points(conn, band_code):
    rows = conn.execute(
        select(sight_cells)
        .where(sight_cells.c.band == band_code)
        .order_by(sight_cells.c.y, sight_cells.c.x)
    ).mappings()
    return [dict(row) for row in rows]


def _cluster_layout(band, points, clusters):
    payload = {'band': dict(band), 'points': deepcopy(points), 'clusters': clusters}
    result = _calculator()(payload)
    return result['layout']


def _labels(layout):
    return {str(point['code']): int(point['cluster']) for point in layout}


def _edge_list(points):
    by_position = {(int(p['x']), int(p['y'])): str(p['code']) for p in points}
    edges = []
    incident = {}
    for point in points:
        x, y = int(point['x']), int(point['y'])
        code = str(point['code'])
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            other = by_position.get((x + dx, y + dy))
            if other is None:
                continue
            edge = tuple(sorted((code, other)))
            if edge not in edges:
                edges.append(edge)
            incident.setdefault(code, []).append(other)
    return edges, incident


def simulate_ranking(points, clusters, margin, band=None, baseline_layout=None,
                     candidate_codes=None, plan_layout=None):
    """逐格做四项单读数扰动，并统计同簇邻格关系翻转次数。"""
    need(len(points) >= clusters, '观测格数量不足以划分灯组')
    band = band or {'cols': max(int(p['x']) for p in points) + 1,
                    'rows': max(int(p['y']) for p in points) + 1}

    if baseline_layout is None:
        baseline_layout = plan_layout or _cluster_layout(band, points, clusters)
    baseline = _labels(baseline_layout)
    edges, incident = _edge_list(points)
    base_same_edge = {
        edge: baseline.get(edge[0]) == baseline.get(edge[1])
        for edge in edges
    }
    base_neighbor_sets = {
        code: {n for n in neighbors if baseline.get(n) == baseline.get(code)}
        for code, neighbors in incident.items()
    }

    candidates = set(map(str, candidate_codes)) if candidate_codes is not None else None
    ranking = []

    for target_point in sorted(points, key=lambda p: (int(p['y']), int(p['x']), str(p['code']))):
        code = str(target_point['code'])
        if candidates is not None and code not in candidates:
            continue

        score = 0
        edge_score = 0
        trial_count_with_change = 0
        trials = []

        for reading, label in (('shade', '遮挡'), ('spill', '串光')):
            for direction, sign in (('up', 1), ('down', -1)):
                requested = float(target_point[reading]) + sign * margin
                adjusted = round(min(1.0, max(0.0, requested)), 6)
                trial_points = deepcopy(points)
                for point in trial_points:
                    if str(point['code']) == code:
                        point[reading] = adjusted
                        break

                layout = _cluster_layout(band, trial_points, clusters)
                trial_labels = _labels(layout)
                trial_same_edge = {
                    edge: trial_labels.get(edge[0]) == trial_labels.get(edge[1])
                    for edge in edges
                }
                edge_changes = sum(
                    1 for edge in edges
                    if base_same_edge[edge] != trial_same_edge[edge]
                )

                trial_neighbor_set = {
                    n for n in incident.get(code, [])
                    if trial_labels.get(n) == trial_labels.get(code)
                }
                neighbor_changes = len(
                    base_neighbor_sets.get(code, set()) ^ trial_neighbor_set
                )
                score += neighbor_changes
                edge_score += edge_changes
                if neighbor_changes:
                    trial_count_with_change += 1

                trials.append({
                    'reading': reading,
                    'reading_label': label,
                    'direction': direction,
                    'sign': sign,
                    'delta': sign * margin,
                    'requested_value': requested,
                    'value': adjusted,
                    'adjusted': adjusted,
                    'neighbor_changes': neighbor_changes,
                    'changes': neighbor_changes,
                    'edge_changes': edge_changes,
                    'same_neighbors': sorted(trial_neighbor_set),
                    'clusters': trial_labels,
                })

        ranking.append({
            'code': code,
            'cell': code,
            'x': int(target_point['x']),
            'y': int(target_point['y']),
            'score': score,
            'priority_score': score,
            'instability': score,
            'change_score': score,
            'change_count': score,
            'changes': score,
            'neighbor_changes': score,
            'same_cluster_neighbor_changes': score,
            'edge_changes': edge_score,
            'global_edge_changes': edge_score,
            'changed_trial_count': trial_count_with_change,
            'max_trial_changes': max((item['neighbor_changes'] for item in trials), default=0),
            'trials': trials,
            'probes': {f"{t['reading']}_{t['direction']}": t for t in trials},
        })

    ranking.sort(key=lambda item: (-item['score'], item['y'], item['x'], item['code']))
    for index, item in enumerate(ranking, start=1):
        item['rank'] = index
        item['rank_no'] = index
        item['priority'] = index
        item['position'] = index
        item['order'] = index
    return ranking


def _batch_rows(conn, band_code=None):
    query = select(retest_batches)
    if band_code is not None:
        query = query.where(retest_batches.c.band == band_code)
    return [dict(row) for row in conn.execute(
        query.order_by(retest_batches.c.batch_no)
    ).mappings()]


def _latest_batch(conn, band_code):
    rows = _batch_rows(conn, band_code)
    return rows[-1] if rows else None


def _resolve_band(conn, data, cell=None):
    band_code = _data_value(data,'band', 'band_code')
    if band_code:
        return get(conn, sculpture_bands, band_code, lock=True)
    if cell is not None:
        return get(conn, sculpture_bands, cell['band'], lock=True)
    return None


def _resolve_cell(conn, data, band_code=None):
    candidate = _data_value(data,'cell', 'cell_code', 'station', 'target')
    if candidate is None:
        code = _data_value(data,'code')
        # 既有页面习惯把“观察位编号”放在 code；若该值是观测格，则按格处理。
        if code is not None and conn.execute(
            select(sight_cells.c.code).where(sight_cells.c.code == str(code))
        ).scalar() is not None:
            candidate = str(code)
    if candidate is None:
        return None
    row = conn.execute(
        select(sight_cells).where(sight_cells.c.code == str(candidate))
    ).mappings().first()
    need(row is not None, f'找不到观测格 {candidate}')
    cell = dict(row)
    if band_code is not None:
        need(cell['band'] == band_code, '观测格不属于该投影带')
    return cell


def _resolve_batch(conn, data, lock=False, required=True):
    ref = _data_value(data,'batch', 'batch_code', 'retest_batch', 'plan', 'retest_plan')
    if ref is not None:
        return get(conn, retest_batches, str(ref), lock=lock)

    # 有些调用把批次号直接放在 code；只有它确实是 retest_batches 主键时才按批次处理。
    code_ref = _data_value(data, 'code', 'id')
    if code_ref is not None:
        query = select(retest_batches).where(retest_batches.c.code == str(code_ref))
        if lock:
            query = query.with_for_update()
        row = conn.execute(query).mappings().first()
        if row is not None:
            return dict(row)

    band_code = _data_value(data,'band', 'band_code')
    if band_code is None:
        cell = _resolve_cell(conn, data)
        if cell is not None:
            band_code = cell['band']
    if band_code is not None:
        query = select(retest_batches).where(retest_batches.c.band == str(band_code))
        if lock:
            query = query.with_for_update()
        rows = conn.execute(
            query.order_by(retest_batches.c.batch_no)
        ).mappings().fetchall()
        if rows:
            return dict(rows[-1])

    need(not required, '请先填写灯组数、误差幅度和名额进行试算')
    return None


def create_plan(conn, user, data):
    _ensure_memory_buckets(conn)
    band = get(conn, sculpture_bands, _data_value(data,'band'), lock=True)
    clusters = _clusters_value(data)
    margin = normalize_margin(_data_value(data,'error_margin', 'margin', 'tolerance', 'error_range', 'delta'))
    quota = _quota_value(data)
    points = _all_points(conn, band['code'])
    need(len(points) == band['cols'] * band['rows'], '网格有缺测，补齐后再安排补测')

    plan_layout = None
    plan_code = _data_value(data,'plan_code', 'map_code', 'original_plan', 'base_plan', 'shadow_plan', 'plan')
    if plan_code:
        plan = get(conn, shadow_plans, str(plan_code))
        need(plan['band'] == band['code'], '原分簇图谱不属于该投影带')
        plan_layout = plan['layout']
        plan_code = plan['code']
    else:
        # 有已归档原分簇时优先以它为比较基线；没有再用当前读数现算基线。
        plan_rows = conn.execute(
            select(shadow_plans).where(shadow_plans.c.band == band['code'])
        ).mappings().fetchall()
        matching = [dict(row) for row in plan_rows if int(row['clusters']) == clusters]
        if matching:
            plan = max(matching, key=lambda row: (int(row.get('revision') or 0), str(row['code'])))
            plan_layout = plan['layout']
            plan_code = plan['code']

    ranking = simulate_ranking(
        points, clusters, margin, band=band, baseline_layout=plan_layout
    )

    existing_code = _data_value(data,'code', 'batch_code')
    if existing_code is not None:
        existing = conn.execute(
            select(retest_batches).where(retest_batches.c.code == str(existing_code))
        ).mappings().first()
        if existing is not None:
            row = dict(existing)
            same = (
                row['band'] == band['code']
                and int(row['clusters']) == clusters
                and abs(float(row['margin']) - margin) < 1e-12
                and int(row['quota']) == quota
            )
            need(same, '补测批次编号已用于不同参数，请更换编号')
            return batch_view(conn, row['code'])
    else:
        # 观测页表单没有要求批次号：同一投影带重复提交时更新当前安排，
        # 保留已派单和已占名额，避免重试表单意外开出第二个名额池。
        current = _latest_batch(conn, band['code'])
        if current is not None:
            used = len(_orders_for_batch(conn, current['code']))
            need(quota >= used, '已派名额多于新名额，不能下调；已占名额交回也不退还')
            conn.execute(retest_batches.update().where(
                retest_batches.c.code == current['code']
            ).values(
                plan_code=plan_code,
                baseline_revision=int(band['revision']),
                clusters=clusters,
                margin=margin,
                quota=quota,
                used=used,
                status='领单中',
                ranking=ranking,
            ))
            return batch_view(conn, current['code'])

    batch_no = len(_batch_rows(conn, band['code'])) + 1
    code = str(existing_code or f"RT-{band['code']}-R{band['revision']}-B{batch_no}")
    if len(code) > 64:
        code = f'RT-{uuid4().hex[:16]}'

    row = {
        'code': code,
        'batch_no': batch_no,
        'band': band['code'],
        'plan_code': plan_code,
        'baseline_revision': int(band['revision']),
        'clusters': clusters,
        'margin': margin,
        'quota': quota,
        'used': 0,
        'status': '领单中',
        'ranking': ranking,
        'created_by': user.get('sub'),
    }
    conn.execute(retest_batches.insert().values(**row))
    return batch_view(conn, code)


# 更贴近业务文案的函数别名。
plan_retests = create_plan
plan_retest = create_plan
open_retests = create_plan
rank_retests = create_plan
rank_retest_cells = simulate_ranking
calculate_priority = simulate_ranking
trial_rank = simulate_ranking


def _orders_for_batch(conn, batch_code):
    rows = conn.execute(
        select(retest_orders)
        .where(retest_orders.c.batch == batch_code)
        .order_by(retest_orders.c.rank_no, retest_orders.c.code)
    ).mappings()
    return [dict(row) for row in rows]


def order_view(conn, code):
    row = get(conn, retest_orders, code)
    return _order_dict(row)


def _order_dict(row):
    return dict(row)


def _claim_response(order, view, replayed):
    remaining = int(view.get('remaining_quota', view.get('remaining', 0)))
    return {
        'order': order,
        'replayed': replayed,
        'reused': replayed,
        'quota': view.get('quota'),
        'used': view.get('used'),
        'occupied': view.get('used'),
        'remaining_quota': remaining,
        'remaining_slots': remaining,
        'remaining': remaining,
        'left': remaining,
        'batch': view,
    }


def batch_view(conn, code):
    batch = get(conn, retest_batches, code)
    orders = _orders_for_batch(conn, code)
    used = len(orders)
    if int(batch.get('used', 0)) != used:
        conn.execute(retest_batches.update().where(
            retest_batches.c.code == code
        ).values(used=used))
        batch = get(conn, retest_batches, code)

    ordered_cells = {order['cell'] for order in orders}
    ranking = []
    for entry in batch.get('ranking') or []:
        item = dict(entry)
        item['ordered'] = item['code'] in ordered_cells
        order = next((o for o in orders if o['cell'] == item['code']), None)
        item['order_code'] = order['code'] if order else None
        item['claimed_by'] = order['claimed_by'] if order else None
        item['order_status'] = order['status'] if order else None
        ranking.append(item)

    quota = int(batch['quota'])
    status = batch['status']
    ordered_ranking = sorted(ranking, key=lambda item: item.get('rank_no') or item.get('rank') or 0)
    return {
        **dict(batch),
        'error_margin': batch['margin'],
        'tolerance': batch['margin'],
        'slots': quota,
        'limit': quota,
        'total_slots': quota,
        'priority_order': [item['code'] for item in ordered_ranking],
        'dispatch_order': [item['code'] for item in ordered_ranking[:quota]],
        'top_priority': ordered_ranking[0]['code'] if ordered_ranking else None,
        'quota_total': quota,
        'occupied': used,
        'claimed_count': used,
        'remaining_quota': max(0, quota - used),
        'remaining_slots': max(0, quota - used),
        'remaining': max(0, quota - used),
        'paused': status != '领单中',
        'state': status,
        'candidates': [item for item in ranking if not item['ordered']],
        'queue': ranking,
        'ranking': ranking,
        'orders': orders,
    }


def board(conn, band_code=None, code=None):
    _ensure_memory_buckets(conn)
    if code:
        view = batch_view(conn, str(code))
    else:
        batch = _latest_batch(conn, str(band_code)) if band_code else None
        if batch is None and band_code is None:
            rows = _batch_rows(conn)
            batch = rows[-1] if rows else None
        if batch is None:
            return {'status': '未试算', 'paused': False, 'ranking': [], 'orders': [], 'candidates': []}
        view = batch_view(conn, batch['code'])
    cells = _all_points(conn, view['band'])
    view['cells'] = cells
    return view


def _find_existing_claim(conn, data, batch_code, cell):
    key = _data_value(data,'claim_key', 'request_key', 'idempotency_key', 'key', 'claim_id', 'request_id', 'idempotency_token')
    if key is not None:
        row = conn.execute(
            select(retest_orders).where(retest_orders.c.claim_key == str(key))
        ).mappings().first()
        if row is not None:
            return dict(row), 'key'

    code = _data_value(data,'order_code', 'claim_code', 'dispatch_code')
    if code is None:
        # 即使同时给了 cell，code 仍通常是领单号；先按单号查，查不到再按格兜底。
        code = _data_value(data,'code')
    if code is not None:
        row = conn.execute(
            select(retest_orders).where(retest_orders.c.code == str(code))
        ).mappings().first()
        if row is not None:
            return dict(row), 'code'

    if cell is not None:
        row = conn.execute(
            select(retest_orders)
            .where(retest_orders.c.batch == batch_code)
            .where(retest_orders.c.cell == cell['code'])
        ).mappings().first()
        if row is not None:
            return dict(row), 'cell'
    return None, None


def claim_order(conn, user, data, idempotency_key_header=None):
    _ensure_memory_buckets(conn)
    if idempotency_key_header and _data_value(data,'claim_key', 'request_key', 'idempotency_key', 'key') is None:
        # FlexibleRequest 允许额外字段，但显式放到标准位置。
        data.claim_key = idempotency_key_header

    preliminary_cell = _resolve_cell(conn, data)
    batch_ref = _resolve_batch(conn, data, required=False)
    if batch_ref is None:
        existing_any, _ = _find_existing_claim(conn, data, None, None)
        if existing_any is not None:
            batch_ref = {'code': existing_any['batch']}
    if batch_ref is None:
        band = _resolve_band(conn, data, preliminary_cell)
        need(band is not None, '请先选择投影带或补测批次并完成误差试算')
        latest = _latest_batch(conn, band['code'])
        need(latest is not None, '请先填写灯组数、误差幅度和名额进行试算')
        batch_ref = latest

    batch = get(conn, retest_batches, batch_ref['code'], lock=True)
    cell = _resolve_cell(conn, data, band_code=batch['band'])
    existing, match_type = _find_existing_claim(conn, data, batch['code'], cell)
    if existing is not None:
        # 只有同单号或同一幂等键的重试才原样回放；仅同格的新请求必须被拦下。
        if match_type in ('code', 'key'):
            return _claim_response(existing, batch_view(conn, batch['code']), True)
        need(False, '同一格只派给一人，不能重复领单')

    need(batch['status'] == '领单中', '余下格正在按新读数排序，排好前暂停领单')
    orders = _orders_for_batch(conn, batch['code'])
    used = len(orders)
    if int(batch.get('used', 0)) != used:
        conn.execute(retest_batches.update().where(
            retest_batches.c.code == batch['code']
        ).values(used=used))
    need(used < int(batch['quota']), '今晚补测名额已用完；已占名额交回也不退还')

    ordered_cells = {order['cell'] for order in orders}
    ranking = batch.get('ranking') or []
    entry = None
    if cell is None:
        entry = next((item for item in ranking if item['code'] not in ordered_cells), None)
        need(entry is not None, '余下格均已派出或补测，没有可领的格')
        cell = get(conn, sight_cells, entry['code'], lock=True)
    else:
        entry = next((item for item in ranking if item['code'] == cell['code']), None)
        need(entry is not None, '该格不在本次误差试算排名中')
        need(cell['code'] not in ordered_cells, '该格已派出')

    provided_code = _data_value(data,'order_code', 'claim_code', 'dispatch_code')
    raw_code = _data_value(data,'code')
    explicit_cell_ref = _data_value(data,'cell', 'cell_code', 'station', 'target')
    if provided_code is None and raw_code is not None:
        code_is_cell = explicit_cell_ref is None and conn.execute(
            select(sight_cells.c.code).where(sight_cells.c.code == str(raw_code))
        ).scalar() is not None
        if not code_is_cell:
            provided_code = raw_code
    order_code = str(provided_code or f"RT-ORDER-{uuid4().hex[:16]}")
    if len(order_code) > 64:
        order_code = f'RT-ORDER-{uuid4().hex[:16]}'

    key = _data_value(data,'claim_key', 'request_key', 'idempotency_key', 'key', 'claim_id', 'request_id', 'idempotency_token')
    order = {
        'code': order_code,
        'batch': batch['code'],
        'band': batch['band'],
        'cell': cell['code'],
        'x': cell.get('x'),
        'y': cell.get('y'),
        'rank_no': entry.get('rank_no') or entry.get('rank'),
        'score': int(entry.get('score') or 0),
        'claim_key': str(key) if key is not None else None,
        'claimed_by': user['sub'],
        'status': '已派单',
    }

    # 保存点兜底并发：若另一事务已抢先插入同格/同键，回滚本次名额递增并返回语义冲突。
    nested = conn.begin_nested() if hasattr(conn, 'begin_nested') else nullcontext()
    try:
        with nested:
            update_result = conn.execute(retest_batches.update().where(
                retest_batches.c.code == batch['code'],
                retest_batches.c.used == used,
            ).values(used=used + 1))
            if getattr(update_result, 'rowcount', 1) == 0:
                winner, match_type = _find_existing_claim(conn, data, batch['code'], cell)
                if winner is not None:
                    if match_type in ('code', 'key'):
                        return _claim_response(winner, batch_view(conn, batch['code']), True)
                    need(False, '同一格只派给一人，不能重复领单')
                need(False, '今晚补测名额已用完；已占名额交回也不退还')
            conn.execute(retest_orders.insert().values(**order))
    except Exception as exc:
        if type(exc).__name__ != 'IntegrityError' and 'UNIQUE constraint failed' not in str(exc):
            raise
        winner, match_type = _find_existing_claim(conn, data, batch['code'], cell)
        if winner is not None and match_type in ('code', 'key'):
            return _claim_response(winner, batch_view(conn, batch['code']), True)
        need(False, '同一格只派给一人，不能重复领单')

    view = batch_view(conn, batch['code'])
    return _claim_response(order, view, False)


claim_next = claim_order
claim_retest = claim_order


def _resolve_order(conn, data, lock=False):
    ref = _data_value(data,'order', 'order_code', 'claim', 'claim_code', 'code')
    if ref is not None:
        ref = str(ref)
        query = select(retest_orders).where(retest_orders.c.code == ref)
        if lock:
            query = query.with_for_update()
        row = conn.execute(query).mappings().first()
        if row is not None:
            return dict(row)

    cell = _resolve_cell(conn, data)
    if cell is not None:
        query = select(retest_orders).where(retest_orders.c.cell == cell['code'])
        batch_ref = _data_value(data,'batch', 'batch_code')
        if batch_ref is not None:
            query = query.where(retest_orders.c.batch == str(batch_ref))
        if lock:
            query = query.with_for_update()
        rows = conn.execute(query.order_by(retest_orders.c.code)).mappings().fetchall()
        if rows:
            return dict(rows[-1])

    # claim_id 可能是数字或其他调用方标识；最后按字符串幂等键查找。
    claim_id = _data_value(data,'claim_id')
    if claim_id is not None:
        key = str(claim_id)
        row = conn.execute(
            select(retest_orders).where(retest_orders.c.claim_key == key)
        ).mappings().first()
        if row is not None:
            return dict(row)
    need(False, '找不到对应领单')


def _rerank_batch(conn, batch, band):
    points = _all_points(conn, band['code'])
    ordered_rows = _orders_for_batch(conn, batch['code'])
    candidate_codes = {
        point['code'] for point in points
        if point['code'] not in {order['cell'] for order in ordered_rows}
    }
    ranking = simulate_ranking(
        points,
        int(batch['clusters']),
        float(batch['margin']),
        band=band,
        candidate_codes=candidate_codes,
    )
    conn.execute(retest_batches.update().where(
        retest_batches.c.code == batch['code']
    ).values(
        ranking=ranking,
        baseline_revision=int(band['revision']),
        status='领单中' if candidate_codes else '已排完',
    ))
    return get(conn, retest_batches, batch['code'])


def record_measurement(conn, user, data):
    _ensure_memory_buckets(conn)
    order = _resolve_order(conn, data, lock=True)
    batch = get(conn, retest_batches, order['batch'], lock=True)
    band = get(conn, sculpture_bands, batch['band'], lock=True)

    nested = _data_value(data,'reading', 'readings') or {}
    shade = _data_value(data,'shade', 'shade_ratio')
    spill = _data_value(data,'spill', 'spill_ratio')
    if isinstance(nested, dict):
        shade = shade if shade is not None else nested.get('shade')
        spill = spill if spill is not None else nested.get('spill')
    shade = _normalize_ratio(shade)
    spill = _normalize_ratio(spill)

    if shade is not None and spill is not None:
        from domain.plot_checks import record_beam

        beam_data = {
            'band': band['code'],
            'x': int(order['x']),
            'y': int(order['y']),
            'shade': shade,
            'spill': spill,
        }
        record_beam(conn, SimpleNamespace(**beam_data, model_dump=lambda: dict(beam_data)))
        band = get(conn, sculpture_bands, band['code'], lock=True)

    values = {
        'status': '已补测',
        'recorded_by': user['sub'],
    }
    if shade is not None:
        values['shade'] = shade
    if spill is not None:
        values['spill'] = spill
    conn.execute(retest_orders.update().where(
        retest_orders.c.code == order['code']
    ).values(**values))

    batch_row = get(conn, retest_batches, order['batch'], lock=True)
    _rerank_batch(conn, batch_row, band)
    updated = order_view(conn, order['code'])
    view = batch_view(conn, order['batch'])
    return {'order': updated, 'batch': view, 'replayed': False}


record_retest = record_measurement


def return_order(conn, user, data):
    _ensure_memory_buckets(conn)
    order = _resolve_order(conn, data, lock=True)
    if order['status'] == '已交回':
        return {'order': order, 'replayed': True, 'reused': True,
                'quota_refunded': False,
                'detail': '已交回；已占名额不退还'}

    need(order['status'] in ('已派单', '已领单', '已补测'), '仅已派出的补测单可以交回')
    conn.execute(retest_orders.update().where(
        retest_orders.c.code == order['code']
    ).values(status='已交回', returned_by=user['sub']))

    # 明确不减少 retest_batches.used：已占名额不退。
    updated = order_view(conn, order['code'])
    view = batch_view(conn, order['batch'])
    return {'order': updated, 'replayed': False, 'quota_refunded': False,
            'remaining_quota': view['remaining_quota'], 'batch': view}


return_retest = return_order


def rerank(conn, user, data):
    _ensure_memory_buckets(conn)
    batch_ref = _resolve_batch(conn, data, lock=True)
    batch = get(conn, retest_batches, batch_ref['code'], lock=True)
    if _data_value(data,'clusters') is not None:
        clusters = _clusters_value(data)
        margin = normalize_margin(_data_value(data,'error_margin', 'margin', 'tolerance', 'error_range', 'delta',
                                             default=batch['margin']))
        conn.execute(retest_batches.update().where(retest_batches.c.code == batch['code']).values(
            clusters=clusters, margin=margin, status='排序中'
        ))
        batch = get(conn, retest_batches, batch['code'], lock=True)

    band = get(conn, sculpture_bands, batch['band'], lock=True)
    conn.execute(retest_batches.update().where(
        retest_batches.c.code == batch['code']
    ).values(status='排序中'))
    _rerank_batch(conn, batch, band)
    return batch_view(conn, batch['code'])
