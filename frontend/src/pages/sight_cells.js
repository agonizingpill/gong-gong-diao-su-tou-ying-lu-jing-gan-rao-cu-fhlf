import {workspace} from '../workspace.js';
import {el} from '../dom.js';
import {dataView, status} from '../widgets.js';
import {request} from '../api.js';

function chip(label, value, tone = '') {
  return el('div', {class: 'chip ' + tone}, el('span', {}, label), el('strong', {}, String(value ?? '—')));
}

function boardTable(board) {
  const rows = board.ranking || [];
  if (!rows.length) return status('尚未试算。填写灯组数、误差幅度和名额后，这里会按同簇邻格变动次数排名。');
  return el('div', {class: 'scroll'}, el('table', {class: 'retest-ranking'},
    el('thead', {}, el('tr', {},
      el('th', {scope: 'col'}, '名次'),
      el('th', {scope: 'col'}, '观测格'),
      el('th', {scope: 'col'}, '同簇邻格变动'),
      el('th', {scope: 'col'}, '四项试算'),
      el('th', {scope: 'col'}, '派单状态'),
      el('th', {scope: 'col'}, '领单操作'))),
    el('tbody', {}, rows.map(row => {
      const busy = row.order_code ? `${row.order_status} · ${row.order_code}` : '待领单';
      const button = row.order_code
        ? el('span', {class: 'muted'}, busy)
        : el('button', {
            type: 'button',
            class: 'quiet claim-cell',
            'data-cell': row.code,
            title: `领取 ${row.code}`,
          }, `领取 ${row.code}`);
      return el('tr', {},
        el('td', {}, String(row.rank ?? row.rank_no ?? '')),
        el('td', {}, row.code),
        el('td', {}, String(row.score ?? row.changes ?? 0)),
        el('td', {}, `遮挡↑${row.probes?.shade_up?.neighbor_changes ?? 0} / 遮挡↓${row.probes?.shade_down?.neighbor_changes ?? 0}；串光↑${row.probes?.spill_up?.neighbor_changes ?? 0} / 串光↓${row.probes?.spill_down?.neighbor_changes ?? 0}`),
        el('td', {}, row.claimed_by ? `${busy}（${row.claimed_by}）` : busy),
        el('td', {}, button));
    }))));
}

function ordersTable(board) {
  const rows = board.orders || [];
  if (!rows.length) return status('暂无领单。');
  return el('div', {class: 'scroll'}, el('table', {},
    el('thead', {}, el('tr', {},
      el('th', {scope: 'col'}, '领单号'), el('th', {scope: 'col'}, '批次'),
      el('th', {scope: 'col'}, '观测格'), el('th', {scope: 'col'}, '名次'),
      el('th', {scope: 'col'}, '领单人'), el('th', {scope: 'col'}, '状态'),
      el('th', {scope: 'col'}, '补测读数'))),
    el('tbody', {}, rows.map(o => el('tr', {},
      el('td', {}, o.code), el('td', {}, o.batch), el('td', {}, o.cell),
      el('td', {}, String(o.rank_no ?? '')), el('td', {}, o.claimed_by),
      el('td', {}, o.status),
      el('td', {}, o.shade == null ? '—' : `遮挡 ${o.shade} / 串光 ${o.spill}`))))));
}

async function mountRetestBoard(host, band) {
  try {
    const board = await request('/retest_board?band=' + encodeURIComponent(band || 'BANK-01'));
    if (!host.isConnected) return;
    host.replaceChildren(
      el('div', {class: 'retest-head'},
        el('h2', {}, '今晚补测派单'),
        el('p', {}, '逐格试算遮挡、串光分别上调和下调；每次只改一项读数。按同簇邻格关系变动总数从多到少派。')),
      el('div', {class: 'chips'},
        chip('批次', board.code || '未建立'),
        chip('状态', board.status || '未试算', board.paused ? 'warn' : 'ok'),
        chip('名额', board.quota == null ? '—' : `${board.used ?? board.occupied ?? 0}/${board.quota}`),
        chip('剩余可领', board.remaining_quota ?? board.remaining ?? '—'),
        chip('灯组数', board.clusters ?? '—'),
        chip('误差幅度', board.error_margin ?? board.margin ?? '—')),
      board.paused ? status('正在按补测后的新读数重新排名；排好前暂停领单。', 'error') : null,
      boardTable(board),
      el('h3', {}, '领单留痕'),
      ordersTable(board),
    );
    host.querySelectorAll('button.claim-cell').forEach(button => {
      button.addEventListener('click', async () => {
        button.disabled = true;
        try {
          const cell = button.dataset.cell;
          await request('/sight_cells/claim-retest', {
            band: board.band || band,
            batch: board.code,
            cell,
          });
          await mountRetestBoard(host, band);
        } catch (error) {
          host.prepend(status(error.message, 'error'));
          button.disabled = false;
        }
      });
    });
  } catch (error) {
    host.replaceChildren(status('补测派单台暂不可用：' + error.message, 'error'));
  }
}

function sightDataView(rows) {
  const band = rows[0]?.band || 'BANK-01';
  const host = el('section', {class: 'retest-board', 'aria-label': '补测名额与领单'});
  void mountRetestBoard(host, band);
  return el('div', {class: 'sight-layout'},
    host,
    el('section', {class: 'sight-readings'},
      el('h2', {}, '遮挡观测格'),
      dataView(rows, page.columns, page.view)));
}

const newClaimCode = () => `RT-${Date.now().toString(36)}-${Math.random().toString(16).slice(2, 8)}`;

const page = {
  "title": "遮挡与串光观察格",
  "module": "遮挡观测格",
  "caption": "遮挡观测格",
  "detail": "以方格记录试投覆盖。领班在本页填写灯组数、误差幅度和今晚名额，按误差幅度逐格扰动遮挡和串光，同簇邻格变动多的格优先补测；并发领单同格只派一人，重试不重复占名额。",
  "path": "/sight_cells",
  "columns": [
    {"name": "code", "label": "编号"},
    {"name": "band", "label": "投影带"},
    {"name": "x", "label": "列坐标"},
    {"name": "y", "label": "行坐标"},
    {"name": "shade", "label": "遮挡面积比"},
    {"name": "spill", "label": "串光面积比"},
    {"name": "owner", "label": "当前责任灯组"},
    {"name": "protected", "label": "雕塑保护观察位"}
  ],
  "layout": "flip",
  "view": "table",
  "renderData": sightDataView,
  "actions": [
    {
      "name": "plan_retests",
      "label": "试算并排定派单顺序",
      "path": "/sight_cells/plan-retests",
      "fields": [
        {"name": "band", "label": "投影带", "kind": "text", "initial": "BANK-01"},
        {"name": "clusters", "label": "灯组数", "kind": "int", "initial": 3},
        {"name": "error_margin", "label": "误差幅度", "kind": "float", "initial": 0.05, "step": "0.01", "min": "0", "max": "1"},
        {"name": "quota", "label": "名额", "kind": "int", "initial": 3},
        {"name": "code", "label": "批次号（可空；同号重试返回原批次）", "kind": "text", "initial": "", "required": false}
      ],
      "help": "误差幅度按 0–1 面积比填写（0.05 表示 5%；误填 5 也按 5% 处理）。每格分别试算遮挡上调/下调、串光上调/下调，每次只改一项读数；按同簇邻格变动总次数排名。",
      "roles": ["operator", "reviewer"],
      "success": "已排好"
    },
    {
      "name": "claim_retest",
      "label": "提交领单",
      "path": "/sight_cells/claim-retest",
      "fields": [
        {"name": "code", "label": "领单号（掉线重试用同一个）", "kind": "text", "initial": newClaimCode()},
        {"name": "band", "label": "投影带", "kind": "text", "initial": "BANK-01"},
        {"name": "cell", "label": "要领取的同一格（留空则领名次最前格）", "kind": "text", "initial": "", "required": false}
      ],
      "help": "两人同时提交时，同一格只派给一人。同一领单号或幂等键重试返回原单，不会重复扣名额。",
      "roles": ["operator", "reviewer"],
      "success": "领单已处理"
    },
    {
      "name": "record_retest",
      "label": "记下补测新读数",
      "path": "/sight_cells/record-retest",
      "fields": [
        {"name": "code", "label": "领单号（也可填观测格编号）", "kind": "text", "initial": "RT-DEMO-01"},
        {"name": "shade", "label": "新遮挡读数", "kind": "float", "initial": 0.47},
        {"name": "spill", "label": "新串光读数", "kind": "float", "initial": 0.5}
      ],
      "help": "写入补测读数后，余下格立刻按新读数重新排名；排名完成前领单会暂停。",
      "roles": ["operator", "reviewer"],
      "success": "补测已记下"
    },
    {
      "name": "return_retest",
      "label": "交回已派单",
      "path": "/sight_cells/return-retest",
      "fields": [
        {"name": "code", "label": "要领回/交回的派单号", "kind": "text", "initial": "RT-DEMO-01"}
      ],
      "help": "补测记下后仍可交回；交回只改单据状态，已经占用的今晚补测名额不退还。",
      "roles": ["operator", "reviewer"],
      "success": "已交回"
    },
    {
      "name": "protect_station",
      "label": "登记雕塑保护位",
      "path": "/sight_cells/protect-station",
      "fields": [
        {"name": "code", "label": "要保护的观察位", "kind": "text", "initial": "BANK-01-1-1"}
      ],
      "help": "细部保护标记只用于虚构人物雕塑。",
      "roles": ["reviewer"],
      "success": "已写入"
    }
  ]
};

export const {title} = page;
export const key = "sight_cells";
export async function render(root, role) {
  await workspace(root, role, page);
}
