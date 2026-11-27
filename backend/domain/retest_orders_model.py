from sqlalchemy import (
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Table,
    UniqueConstraint,
)

from core.db import metadata


# 一次今晚补测安排：保存领班填写的灯组数、误差幅度、名额和试算名次。
retest_batches = Table(
    'retest_batches',
    metadata,
    Column('code', String(64), primary_key=True),
    Column('batch_no', Integer, nullable=False, default=1),
    Column('band', String(64), ForeignKey('sculpture_bands.code'), nullable=False),
    Column('plan_code', String(64), nullable=True),
    Column('baseline_revision', Integer, nullable=False),
    Column('clusters', Integer, nullable=False),
    # margin 是规范字段；error_margin/tolerance 仅作为对外别名保留在响应中。
    Column('margin', Float, nullable=False),
    Column('quota', Integer, nullable=False),
    Column('used', Integer, nullable=False, default=0),
    Column('status', String(32), nullable=False, default='领单中'),
    Column('ranking', JSON, nullable=False),
    Column('created_by', String(100), nullable=True),
    UniqueConstraint('band', 'batch_no'),
    CheckConstraint('baseline_revision>=0'),
    CheckConstraint('clusters between 2 and 4'),
    CheckConstraint('margin>=0 and margin<=1'),
    CheckConstraint('quota>=0'),
    CheckConstraint('used>=0'),
    CheckConstraint("status in ('排序中','领单中','已暂停','已排完')"),
)


# 领单/派单记录。(batch, cell) 唯一，保证同一格在同一补测批次只派给一人。
retest_orders = Table(
    'retest_orders',
    metadata,
    Column('code', String(64), primary_key=True),
    Column('batch', String(64), ForeignKey('retest_batches.code'), nullable=False),
    Column('band', String(64), ForeignKey('sculpture_bands.code'), nullable=False),
    Column('cell', String(64), ForeignKey('sight_cells.code'), nullable=False),
    Column('x', Integer, nullable=True),
    Column('y', Integer, nullable=True),
    Column('rank_no', Integer, nullable=True),
    Column('score', Integer, nullable=False, default=0),
    Column('claim_key', String(160), nullable=True, unique=True),
    Column('claimed_by', String(100), nullable=False),
    Column('status', String(32), nullable=False, default='已派单'),
    Column('shade', Float, nullable=True),
    Column('spill', Float, nullable=True),
    Column('recorded_by', String(100), nullable=True),
    Column('returned_by', String(100), nullable=True),
    Column('result', JSON, nullable=True),
    UniqueConstraint('batch', 'cell', name='uq_retest_orders_batch_cell'),
    CheckConstraint("status in ('已派单','已领单','已补测','已交回')"),
    CheckConstraint('shade is null or shade between 0 and 1'),
    CheckConstraint('spill is null or spill between 0 and 1'),
)

# 更贴近部分现场文案的变量别名；真实表仍只有 retest_orders。
retest_claims = retest_orders
retest_dispatches = retest_orders
retest_tasks = retest_orders
