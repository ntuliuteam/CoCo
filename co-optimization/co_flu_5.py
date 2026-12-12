import json
import networkx as nx
import random
import itertools
import os
import time
import math
import csv

import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np

from generate_flu_rcs import generate_rcs
from extract_coherence_stats import parse_stats
from runner_MARCO_vips import ICN_env
from plot_results import save_progress_to_csv, plot_optimization_progress
from extract_network_stats import parse_performance_stats, save_performance_to_csv
import heapq

parse_stats_path = "/data/guochu/gem5/5paper/16c/sensitivity/flu_5/stats.txt"
CSV_OUTPUT_PATH = "/home/guochu/gem5/output/co_optimization/Tables/16c/sensitivity/flu_5"
os.makedirs(CSV_OUTPUT_PATH, exist_ok=True)

PERFORMANCE_OUTPUT_DIR = "/home/guochu/gem5/output/co_optimization/Tables/16c/sensitivity/flu_5"
os.makedirs(PERFORMANCE_OUTPUT_DIR, exist_ok=True)

num_cores=16
# Load the coherence-aware task graph from JSON
def load_task_graph(json_path):
    with open(json_path) as f:
        data = json.load(f)
    G = nx.DiGraph()
    for n in data['nodes']:
        G.add_node(n['id'], busy_time=n.get('busy_time', 0))
    for e in data['edges']:
        G.add_edge(e['source'], e['target'], weight=e['weight'], coherence_time=e['coherence_time'])
    return G

'''
# Evaluate cost considering coherence weight, hops, and core busy time
"""
def evaluate_custom_cost(G, task_to_core, mesh_width, link_weights):
    direction_map = {
        (1, 0): link_weights[0],  # East
        (-1, 0): link_weights[1], # West
        (0, 1): link_weights[2],  # South
        (0, -1): link_weights[3]  # North
    }

    cost = 0
    for u, v, attr in G.edges(data=True):
        c_u, c_v = task_to_core[u], task_to_core[v]
        x1, y1 = divmod(c_u, mesh_width)
        x2, y2 = divmod(c_v, mesh_width)
        dx, dy = x2 - x1, y2 - y1

        hops = []
        if dx != 0:
            hops.extend([((1 if dx > 0 else -1), 0)] * abs(dx))
        if dy != 0:
            hops.extend([(0, (1 if dy > 0 else -1))] * abs(dy))

        # Assign higher importance to hop_weight * coherence_time
        hop_weight = sum(direction_map.get(h, 1) for h in hops)
        coherence_time = attr['coherence_time']
        edge_traffic = attr.get('weight', 1)  # Optional: interpret as traffic volume

        cost += (hop_weight * coherence_time * edge_traffic)

    # Optional: penalize core imbalance to promote load-aware routing
    core_loads = [0] * (mesh_width * mesh_width)
    for task, core in task_to_core.items():
        core_loads[core] += G.nodes[task].get('busy_time', 0)

    imbalance = max(core_loads) - min(core_loads)
    cost += 0.1 * imbalance  # Reduce the weight so routing dominates

    return cost
"""

def weighted_route(x1, y1, x2, y2, direction_map):
    """
    Compute the minimum-weight route between two mesh nodes.
    Returns a list of hop directions such as:
    [(1,0),(1,0),(0,1)]
    """

    start = (x1, y1)
    goal = (x2, y2)

    # priority queue for Dijkstra
    pq = [(0, start, [])]

    visited = set()

    while pq:

        cost, (x, y), path = heapq.heappop(pq)

        if (x, y) in visited:
            continue

        visited.add((x, y))

        if (x, y) == goal:
            return path

        for direction in direction_map.keys():

            dx, dy = direction
            nx, ny = x + dx, y + dy

            # limit movement inside mesh bounds
            if nx < 0 or ny < 0:
                continue

            # assume mesh size inferred from coordinates
            # (safe upper bound check done in caller)
            if nx >= 100 or ny >= 100:
                continue

            weight = direction_map[direction]

            heapq.heappush(
                pq,
                (cost + weight, (nx, ny), path + [direction])
            )

    return []
# =========================
# Cost Function
# =========================

def evaluate_custom_cost(G, task_to_core, mesh_width, link_weights):

    direction_map = {
        (1, 0): link_weights[0],   # East
        (-1, 0): link_weights[1],  # West
        (0, 1): link_weights[2],   # North
        (0, -1): link_weights[3]   # South
    }

    direction_counts = [0, 0, 0, 0]
    edge_cost_list = []

    for u, v, attr in G.edges(data=True):

        c_u = task_to_core[u]
        c_v = task_to_core[v]

        x1, y1 = divmod(c_u, mesh_width)
        x2, y2 = divmod(c_v, mesh_width)

        # weight-aware routing
        hops = weighted_route(x1, y1, x2, y2, direction_map)

        hop_weight = sum(direction_map[h] for h in hops)

        # record direction usage
        for h in hops:

            idx = {
                (1, 0): 0,
                (-1, 0): 1,
                (0, 1): 2,
                (0, -1): 3
            }[h]

            direction_counts[idx] += 1

        l1_msgs = float(attr.get("num_l1_l1_messages", 0)) / 1e3

        edge_cost = (
            2.0 * hop_weight / 10 +
            1.0 * l1_msgs
        )

        edge_cost = min(edge_cost, 4.999)

        edge_cost_list.append(edge_cost)

        print(
            f"edge ({u}->{v}) | "
            f"hop_weight={hop_weight:.2f} | "
            f"l1_msgs={l1_msgs:.2f} | "
            f"edge_cost={edge_cost:.2f}"
        )

        if edge_cost_list:
            avg_edge_cost = np.mean(edge_cost_list)
            max_edge_cost = np.max(edge_cost_list) #bottleneck
        else:
            avg_edge_cost = 0
            max_edge_cost = 0

    # directional variance
    total_hops = sum(direction_counts)

    if total_hops > 0:

        probs = [c / total_hops for c in direction_counts]
        direction_var = np.var(probs)

    else:

        direction_var = 0

    # final total cost
    total_cost = (
        0.6 * avg_edge_cost +
        0.3 * max_edge_cost +
        0.1 * direction_var
    )

    print(
        f"\nCost Summary -> "
        f"AvgEdge: {avg_edge_cost:.3f}, "
        f"MaxEdge: {max_edge_cost:.3f}, "
        f"DirVar: {direction_var:.4f}, "
        f"TotalCost: {total_cost:.3f}\n"
    )

    return total_cost
'''

# Evaluate cost considering coherence weight, hops, and core busy time

def evaluate_custom_cost(G, task_to_core, mesh_width, link_weights):
    direction_map = {(1, 0): link_weights[0], (-1, 0): link_weights[1],
                     (0, 1): link_weights[2], (0, -1): link_weights[3]}
    total_cost, direction_counts, estimated_end_times = 0, [0] * 4, []

    core_loads = [0] * (mesh_width * mesh_width)

    for u, v, attr in G.edges(data=True):
        c_u, c_v = task_to_core[u], task_to_core[v]
        x1, y1, x2, y2 = *divmod(c_u, mesh_width), *divmod(c_v, mesh_width)
        dx, dy = x2 - x1, y2 - y1

        hops = [(1 if dx > 0 else -1, 0)] * abs(dx) + [(0, 1 if dy > 0 else -1)] * abs(dy)

        for h in hops:
            idx = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}.get(h)
            if idx is not None:
                direction_counts[idx] += 1

        hop_weight = sum(direction_map[h] for h in hops)

        coherence_time = float(attr.get('coherence_time',0)) / 1e9

        traffic = float(attr.get('weight',1))
        traffic_cost = traffic * len(hops)

        edge_cost = (
            0.2 * hop_weight +
            0.59 * coherence_time 
            #1.5 * traffic_cost
        )

        #print(
            #f"edge ({u}->{v}) -> "
            #f"hop: {hop_weight:.2f}, "
            #f"coherence: {2.0*coherence_time:.2f}, "
            #f"traffic: {1.5*traffic_cost:.2f}"
        #)

        total_cost += edge_cost

        

        tau_v = G.nodes[v].get("busy_time", 0)
        Dm = hop_weight + traffic_cost + coherence_time + tau_v
        estimated_end_times.append(Dm)

        core_loads[c_u] += G.nodes[u].get("busy_time", 0)

    # Load imbalance penalty
    imbalance = max(core_loads) - sum(core_loads) / len(core_loads)
    total_cost += 0.2 * imbalance

    # Directional fairness penalty
    total_hops = sum(direction_counts)
    if total_hops > 0:
        probs = [c / total_hops for c in direction_counts]
        total_cost += 0.5 * np.var(probs)

    schedule_length = max(estimated_end_times) if estimated_end_times else 0
    #print(f"total cost:{total_cost:.2f}")
    return total_cost    
    
    
# Tabu Search task mapper adapted for coherence and load balancing
def tabu_search_task_mapping(G, num_cores, mesh_width, max_iter=100, tabu_tenure=15):
    tasks = list(G.nodes)
    best_mapping = {t: random.randint(0, num_cores - 1) for t in tasks}
    best_weights = [1, 1, 1, 1]
    best_score = evaluate_custom_cost(G, best_mapping, mesh_width, best_weights)
    tabu_list = []

    for iteration in range(max_iter):
        for _ in range(len(tasks)):
            t1, t2 = random.sample(tasks, 2)
            if (t1, t2) not in tabu_list and (t2, t1) not in tabu_list:
                candidate = dict(best_mapping)
                candidate[t1], candidate[t2] = best_mapping[t2], best_mapping[t1]
                trial_weights = [random.randint(1, 4) for _ in range(4)]
                score = evaluate_custom_cost(G, candidate, mesh_width, trial_weights)
                if score < best_score:
                    best_mapping = candidate
                    best_weights = trial_weights
                    best_score = score
                    tabu_list.append((t1, t2))
                    if len(tabu_list) > tabu_tenure:
                        tabu_list.pop(0)
                    break  # Accept first improving move

    return best_mapping, best_weights

"""
# RL-inspired routing search with decaying exploration
def adaptive_search_weights(G, task_to_core, mesh_width, alpha=0.2, decay=0.95, max_iter=100):
    weights = [1, 1, 1, 1]
    best_score = evaluate_custom_cost(G, task_to_core, mesh_width, weights)
    best_weights = list(weights)
    for i in range(max_iter):
        direction = random.randint(0, 3)
        step = random.choice([-1, 1])
        new_weights = list(weights)
        new_weights[direction] = max(1, min(4, new_weights[direction] + step))
        score = evaluate_custom_cost(G, task_to_core, mesh_width, new_weights)
        if score < best_score or random.random() < alpha:
            weights = list(new_weights)
            if score < best_score:
                best_score = score
                best_weights = list(new_weights)
        alpha *= decay
    return best_weights, best_score
"""
# Revised RL-Inspired Routing Search using Simulated Annealing
# Actor-Critic model for learning link weights
def get_route_for_message(u, v, task_to_core, mesh_width, link_weights):
    core_u, core_v = task_to_core[u], task_to_core[v]
    x1, y1 = divmod(core_u, mesh_width)
    x2, y2 = divmod(core_v, mesh_width)

    route = []
    dx, dy = x2 - x1, y2 - y1

    while dx != 0 or dy != 0:
        directions = []
        if dx > 0: directions.append(((1, 0), link_weights[0]))
        elif dx < 0: directions.append(((-1, 0), link_weights[1]))
        if dy > 0: directions.append(((0, 1), link_weights[2]))
        elif dy < 0: directions.append(((0, -1), link_weights[3]))
        best_dir = min(directions, key=lambda x: x[1])[0]
        route.append(best_dir)

        if best_dir == (1, 0): dx -= 1
        elif best_dir == (-1, 0): dx += 1
        elif best_dir == (0, 1): dy -= 1
        elif best_dir == (0, -1): dy += 1
    return route
    

class A2CPolicy(nn.Module):

    def __init__(self, input_dim=4, hidden_dim=32, action_dim=4):

        super().__init__()

        self.actor = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, action_dim)
        )

        self.critic = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1)
        )

    def forward(self, x):

        policy_logits = self.actor(x)
        state_value = self.critic(x)

        return policy_logits, state_value
        
def train_a2c_link_weights(G, task_to_core, mesh_width, episodes=200):

    model = A2CPolicy()
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)

    gamma = 0.99
    temperature = 1.5

    best_weights = None
    best_cost = float("inf")

    # state = current link weights
    state = torch.tensor([random.randint(1,4) for _ in range(4)], dtype=torch.float32)

    for ep in range(episodes):

        input_state = state.unsqueeze(0)

        policy_logits, value = model(input_state)
        value = value.squeeze()

        # softmax policy
        probs = torch.softmax(policy_logits / temperature, dim=-1).squeeze()

        # sample action (which direction to modify)
        action = torch.multinomial(probs, 1).item()

        # ----- Environment transition -----
        next_state = state.clone()

        # modify the selected direction weight
        change = random.choice([-1, 1])
        next_state[action] = max(1, min(4, next_state[action] + change))

        weights = [int(w.item()) for w in next_state]

        # evaluate routing cost
        cost = evaluate_custom_cost(G, task_to_core, mesh_width, weights)

        reward = -cost
        reward_tensor = torch.tensor(reward, dtype=torch.float32)

        # next state value
        _, next_value = model(next_state.unsqueeze(0))
        next_value = next_value.squeeze()

        target = reward_tensor + gamma * next_value.detach()

        advantage = target - value

        log_prob = torch.log(probs[action] + 1e-8)

        actor_loss = -log_prob * advantage.detach()
        critic_loss = advantage.pow(2)

        entropy = -torch.sum(probs * torch.log(probs + 1e-8))

        loss = actor_loss + critic_loss - 0.01 * entropy

        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        # update best solution
        if cost < best_cost:
            best_cost = cost
            best_weights = weights

        # temperature decay (encourage exploitation later)
        temperature = max(0.8, temperature * 0.995)

        state = next_state.clone()


    return best_weights, best_cost
    
    
# Main co-optimization pipeline
def co_optimize_and_run(json_path, num_cores, mesh_width, CSV_OUTPUT_PATH):


    total_t0 = time.perf_counter()

    # ----- pipeline section start (what you want to time as a block) -----
    pipe_t0 = time.perf_counter()

    G = load_task_graph(json_path)
    tasks = list(G.nodes)

    task_to_core, initial_weights = tabu_search_task_mapping(G, num_cores, mesh_width)
    best_weights, best_cost = train_a2c_link_weights(G, task_to_core, mesh_width)

    rcs_path = generate_rcs(len(tasks), num_cores, task_to_core, 0)

    pipeline_time = time.perf_counter() - pipe_t0
    
    print(f"Pipeline Time (load+map+train+rcs): {pipeline_time:.4f} s")
    # ----- pipeline section end -----

    # Run ICN (not counted in pipeline_time, but included in total_time)
    link_weight_str = ",".join(str(w) for w in best_weights)
    ICN_env(rcs_path, link_weight_str)

    total_time = time.perf_counter() - total_t0

    # Console summary
    print("=== Final Co-Optimized Results ===")
    print(f"Link Weights: {best_weights}")
    #print(f"Estimated Schedule Length: {best_schedule:.2f}")
    
    print(f"Total Time (including ICN_env):     {total_time:.4f} s")

    # CSV
    csv_path = os.path.join(CSV_OUTPUT_PATH, "co_optimization_schedule_time.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Metric", "Value (seconds)"])
        w.writerow(["Pipeline Time (load+map+train+rcs)", f"{pipeline_time:.4f}"])
        w.writerow(["Total Co-Optimization Time", f"{total_time:.4f}"])
        #w.writerow(["Estimated Schedule Length", f"{best_schedule:.4f}"])

    return task_to_core, best_weights, pipeline_time, total_time
    
if __name__ == "__main__":
    json_path = "/home/guochu/gem5/output/co_optimization/Tables/16c/flu/flu_task_graph.json"
    #output_dir = "/home/guochu/gem5/output/co_optimization/Tables/16c/flu"
    #os.makedirs(output_dir, exist_ok=True)
    co_optimize_and_run(json_path, num_cores=16, mesh_width=4, CSV_OUTPUT_PATH=CSV_OUTPUT_PATH)
    #parse_stats_file = "/data/guochu/gem5/5paper/16c/flu/stats.txt"
    performance_data = parse_performance_stats(parse_stats_path, num_cores=num_cores)
    save_performance_to_csv(0, performance_data, PERFORMANCE_OUTPUT_DIR)
    parse_stats(parse_stats_path, num_cores, output_file="/home/guochu/gem5/output/co_optimization/Tables/16c/sensitivity/flu_5/coherence_metrics.txt")

