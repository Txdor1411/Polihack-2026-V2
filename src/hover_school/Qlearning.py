import random

# 0..8 grid (3x3). Goal = 8, Trap = 4
GOAL = 8
TRAP = 4
ACTIONS = {
    0: (-1, 0),  # sus
    1: (1, 0),  # jos
    2: (0, -1),  # stanga
    3: (0, 1),  # dreapta
}


def step(state, action):
    row, col = divmod(state, 3)
    dr, dc = ACTIONS[action]
    new_r = max(0, min(2, row + dr))
    new_c = max(0, min(2, col + dc))
    next_state = new_r * 3 + new_c

    if next_state == GOAL:
        return next_state, 10.0, True
    if next_state == TRAP:
        return next_state, -1.0, True
    return next_state, -5.0, False


# Q-table: 9 stari x 4 actiuni
q_table = [[0.0 for _ in range(4)] for _ in range(9)]

alpha = 0.1  # rata de invatare
gamma = 0.9  # factor de actualizare pentru viitor
epsilon = 0.2  # probabilitatea de explorare (actiune aleatorie)

for _episode in range(500):
    state = 0
    done = False
    while not done:
        if random.random() < epsilon:
            action = random.randint(0, 3)
        else:
            action = max(range(4), key=lambda a: q_table[state][a])

        next_state, reward, done = step(state, action)
        best_next = 0.0 if done else max(q_table[next_state])

        q_table[state][action] += alpha * (reward + gamma * best_next - q_table[state][action])
        state = next_state

# Afisam politica invatata (cea mai buna actiune in fiecare stare)
symbols = {0: "↑", 1: "↓", 2: "←", 3: "→"}
for r in range(3):
    row_str = []
    for c in range(3):
        s = r * 3 + c
        if s == GOAL:
            row_str.append("G")
        elif s == TRAP:
            row_str.append("X")
        else:
            best_a = max(range(4), key=lambda a: q_table[s][a])
            row_str.append(symbols[best_a])
    print("  ".join(row_str))
    