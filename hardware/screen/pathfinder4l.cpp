// Ultra-fast C++ -O3 4-Direction Orthogonal 3-Routing-Layer (L1, L3, L4) A* Core
// for Dyad_V1_Screen v2 (4-layer 0.80 mm L-shaped PCB; L2 = 100% Solid GND Plane).
// Architecture directly mirrors the proven zero-DRC Dyad base-main 4-layer router:
//   - Hard mode (allow_soft=0): dynamic foreign copper is an absolute wall -> 0 conflicts!
//   - Soft mode (allow_soft=1): finds minimum blocking edge set to rip up & reroute!
//   - Orthogonal Manhattan highway: L1(1.65) fanout, L3(1.0 H / 1.35 V), L4(1.0 V / 1.35 H).

#include <cmath>
#include <cstdint>
#include <queue>
#include <vector>
#include <algorithm>

struct State {
    float f;
    float g;
    int32_t id;
    int8_t last_d;
    bool operator>(const State& o) const { return f > o.f; }
};

extern "C" {

int32_t astar_rrr_3l(
    int32_t nx, int32_t ny,
    const uint8_t* s_trk,      // [3 * nx * ny] hard static obstacles (board/holes/foreign pads/fixed)
    const uint8_t* s_via,      // [nx * ny] hard static via obstacles (0 Via-in-Pad + outline/holes)
    const int16_t* dyn_trk,    // [3 * nx * ny] dynamic foreign track/via-to-track occupancy
    const int16_t* dyn_via,    // [nx * ny] dynamic foreign track-to-via/via-to-via occupancy
    const uint8_t* same_trk,   // [3 * nx * ny] existing same-net copper (cheap reuse = 0.2)
    const uint8_t* same_via,   // [nx * ny] existing same-net vias (reusable at cost 1.5!)
    const uint8_t* same_via_blk, // [nx * ny] forbidden zone around same-net vias (25 mil hole spacing)
    const float* hist_trk,     // [3 * nx * ny]
    const float* hist_via,     // [nx * ny]
    const int32_t* starts, int32_t n_starts,
    const int32_t* goals,  int32_t n_goals,
    const float* goal_pen,     // [n_goals] optional extra goal cost (or nullptr)
    int32_t allow_soft,
    float soft_penalty,
    float via_cost,
    int32_t max_exp,
    int32_t* out_chain, int32_t max_out
) {
    const int32_t plane = nx * ny;
    const int32_t total = 3 * plane;
    const float INF = 1e30f;

    static std::vector<float> g_score;
    static std::vector<int32_t> parent;
    static std::vector<uint32_t> stamp;
    static std::vector<uint8_t> is_open;
    static std::vector<uint8_t> is_goal;
    static std::vector<float> g_pen_map;
    static uint32_t gen = 0;

    if ((int32_t)g_score.size() != total) {
        g_score.assign(total, INF);
        parent.assign(total, -1);
        stamp.assign(total, 0);
        is_open.assign(total, 0);
        is_goal.assign(total, 0);
        g_pen_map.assign(total, 0.0f);
        gen = 0;
    }
    ++gen;
    if (gen == 0) {
        std::fill(stamp.begin(), stamp.end(), 0);
        gen = 1;
    }

    int32_t tx_min = nx, tx_max = -1, ty_min = ny, ty_max = -1;
    for (int32_t i = 0; i < n_goals; ++i) {
        int32_t li = goals[3 * i];
        int32_t ix = goals[3 * i + 1];
        int32_t iy = goals[3 * i + 2];
        int32_t id = (li * plane) + (ix * ny) + iy;
        if (id >= 0 && id < total) {
            is_goal[id] = 1;
            is_open[id] = 1;
            g_pen_map[id] = goal_pen ? goal_pen[i] : 0.0f;
            if (ix < tx_min) tx_min = ix;
            if (ix > tx_max) tx_max = ix;
            if (iy < ty_min) ty_min = iy;
            if (iy > ty_max) ty_max = iy;
        }
    }

    auto heur = [&](int32_t x, int32_t y) -> float {
        int32_t dx = (x < tx_min) ? (tx_min - x) : ((x > tx_max) ? (x - tx_max) : 0);
        int32_t dy = (y < ty_min) ? (ty_min - y) : ((y > ty_max) ? (y - ty_max) : 0);
        return (float)(dx + dy);
    };

    std::priority_queue<State, std::vector<State>, std::greater<State>> pq;
    for (int32_t i = 0; i < n_starts; ++i) {
        int32_t li = starts[3 * i];
        int32_t ix = starts[3 * i + 1];
        int32_t iy = starts[3 * i + 2];
        int32_t id = (li * plane) + (ix * ny) + iy;
        if (id < 0 || id >= total) continue;
        is_open[id] = 1;
        if (stamp[id] != gen || 0.0f < g_score[id]) {
            stamp[id] = gen;
            g_score[id] = 0.0f;
            parent[id] = -1;
            pq.push({heur(ix, iy), 0.0f, id, -1});
        }
    }

    static const int32_t DX[4] = {1, -1, 0, 0};
    static const int32_t DY[4] = {0, 0, 1, -1};

    int32_t best_goal = -1;
    float best_goal_g = INF;
    int32_t exp_cnt = 0;

    while (!pq.empty()) {
        State cur = pq.top();
        pq.pop();
        if (cur.f >= best_goal_g) break;
        int32_t id = cur.id;
        if (stamp[id] == gen && cur.g > g_score[id] + 1e-5f) continue;

        if (is_goal[id]) {
            float pen = g_pen_map[id];
            if (cur.g + pen < best_goal_g) {
                best_goal_g = cur.g + pen;
                best_goal = id;
            }
            if (pen <= 0.0f) break;
            continue;
        }
        if (++exp_cnt > max_exp) break;

        int32_t li = id / plane;
        int32_t rem = id - li * plane;
        int32_t ix = rem / ny;
        int32_t iy = rem - ix * ny;

        // 4-direction Manhattan moves
        for (int8_t d = 0; d < 4; ++d) {
            int32_t nx_i = ix + DX[d];
            int32_t ny_i = iy + DY[d];
            if (nx_i < 0 || nx_i >= nx || ny_i < 0 || ny_i >= ny) continue;
            int32_t xy = nx_i * ny + ny_i;
            int32_t nid = li * plane + xy;

            bool opened = is_open[nid] != 0;
            if (!opened) {
                if (s_trk[nid]) continue;
                if (!allow_soft && dyn_trk[nid] > 0) continue;
            }

            float base_step;
            if (li == 0)      base_step = 1.15f;                          // L1: planar short L1->L1 & local fanout (0 vias!)
            else if (li == 1) base_step = (DX[d] != 0) ? 1.00f : 2.60f;   // L3: STRICT Horizontal highway (no vertical walls!)
            else              base_step = (DY[d] != 0) ? 1.00f : 2.60f;   // L4: STRICT Vertical highway (no horizontal walls!)

            float step = base_step + ((cur.last_d != -1 && cur.last_d != d) ? 0.20f : 0.0f);
            // Gently discourage tracks from bisecting open via pockets unless needed!
            if (li != 0 && !s_via[xy] && dyn_via[xy] == 0) step += 0.35f;
            if (same_trk[nid]) {
                step = 0.20f;
            } else {
                step += hist_trk[nid];
                if (!opened && dyn_trk[nid] > 0) {
                    step += soft_penalty * (float)dyn_trk[nid];
                }
            }
            float ng = cur.g + step;
            if (stamp[nid] != gen || ng < g_score[nid]) {
                stamp[nid] = gen;
                g_score[nid] = ng;
                parent[nid] = id;
                pq.push({ng + heur(nx_i, ny_i), ng, nid, d});
            }
        }

        // Layer switch via (reuse existing same-net via at cost 1.5, else new 12/24 mil via!)
        int32_t xy = ix * ny + iy;
        if (same_via[xy]) {
            for (int32_t nli = 0; nli < 3; ++nli) {
                if (nli == li) continue;
                int32_t nid = nli * plane + xy;
                bool opened = is_open[nid] != 0;
                if (!opened) {
                    if (s_trk[nid]) continue;
                    if (!allow_soft && dyn_trk[nid] > 0) continue;
                }
                float ng = cur.g + 1.5f + ((!opened && dyn_trk[nid] > 0) ? soft_penalty * (float)dyn_trk[nid] : 0.0f);
                if (stamp[nid] != gen || ng < g_score[nid]) {
                    stamp[nid] = gen;
                    g_score[nid] = ng;
                    parent[nid] = id;
                    pq.push({ng + heur(ix, iy), ng, nid, -1});
                }
            }
        } else if (!s_via[xy] && !same_via_blk[xy]) {
            if (allow_soft || dyn_via[xy] == 0) {
                float vc = via_cost + hist_via[xy] + ((dyn_via[xy] > 0) ? soft_penalty * 2.2f * (float)dyn_via[xy] : 0.0f);
                for (int32_t nli = 0; nli < 3; ++nli) {
                    if (nli == li) continue;
                    int32_t nid = nli * plane + xy;
                    bool opened = is_open[nid] != 0;
                    if (!opened) {
                        if (s_trk[nid]) continue;
                        if (!allow_soft && dyn_trk[nid] > 0) continue;
                    }
                    float ng = cur.g + vc + ((!opened && dyn_trk[nid] > 0) ? soft_penalty * (float)dyn_trk[nid] : 0.0f);
                    if (stamp[nid] != gen || ng < g_score[nid]) {
                        stamp[nid] = gen;
                        g_score[nid] = ng;
                        parent[nid] = id;
                        pq.push({ng + heur(ix, iy), ng, nid, -1});
                    }
                }
            }
        }
    }

    // Clean up goal/open flags
    for (int32_t i = 0; i < n_goals; ++i) {
        int32_t id = (goals[3 * i] * plane) + (goals[3 * i + 1] * ny) + goals[3 * i + 2];
        if (id >= 0 && id < total) { is_goal[id] = 0; is_open[id] = 0; }
    }
    for (int32_t i = 0; i < n_starts; ++i) {
        int32_t id = (starts[3 * i] * plane) + (starts[3 * i + 1] * ny) + starts[3 * i + 2];
        if (id >= 0 && id < total) { is_open[id] = 0; }
    }

    if (best_goal < 0) return 0;

    std::vector<int32_t> rev;
    for (int32_t c = best_goal; c >= 0; c = parent[c]) rev.push_back(c);
    int32_t len = (int32_t)rev.size();
    if (len > max_out) len = max_out;
    for (int32_t i = 0; i < len; ++i) {
        int32_t c = rev[rev.size() - 1 - i];
        int32_t li = c / plane;
        int32_t rem = c - li * plane;
        out_chain[3 * i]     = li;
        out_chain[3 * i + 1] = rem / ny;
        out_chain[3 * i + 2] = rem % ny;
    }
    return len;
}

} // extern "C"
