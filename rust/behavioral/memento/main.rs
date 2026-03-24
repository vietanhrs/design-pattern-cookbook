// Memento — RPG Game Save / Checkpoint System
//
// Problem: A role-playing game needs save-point and checkpoint functionality.
// Players can save at checkpoints and restore their state after dying without
// exposing internal game state to the persistence layer.
//
// Rust angle: Mementos are value types created by cloning the originator's
// internal state. Ownership transfer (not shared references) keeps things
// simple — no Rc/RefCell needed. Rust's derive(Clone) makes snapshot creation
// trivial, and the Caretaker owns a Vec<Memento> that it manages by index.

use std::fmt;

// ── Game state internals ────────────────────────────────────────────────────

#[derive(Debug, Clone, PartialEq)]
pub struct Position { pub x: f32, pub y: f32 }

impl fmt::Display for Position {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "({:.1}, {:.1})", self.x, self.y)
    }
}

#[derive(Debug, Clone)]
pub struct Inventory {
    items: Vec<String>,
    gold:  u32,
}

impl Inventory {
    pub fn new(gold: u32) -> Self { Inventory { items: Vec::new(), gold } }
    pub fn add_item(&mut self, item: &str) { self.items.push(item.to_string()); }
    pub fn spend_gold(&mut self, amount: u32) -> bool {
        if self.gold >= amount { self.gold -= amount; true } else { false }
    }
}

impl fmt::Display for Inventory {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}g, items: [{}]", self.gold, self.items.join(", "))
    }
}

#[derive(Debug, Clone)]
pub struct QuestLog {
    completed: Vec<String>,
    active:    Option<String>,
}

impl QuestLog {
    pub fn new() -> Self { QuestLog { completed: Vec::new(), active: None } }
    pub fn start(&mut self, quest: &str) { self.active = Some(quest.to_string()); }
    pub fn complete(&mut self) {
        if let Some(q) = self.active.take() { self.completed.push(q); }
    }
}

impl fmt::Display for QuestLog {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let active = self.active.as_deref().unwrap_or("none");
        write!(f, "active={active}, done={}", self.completed.len())
    }
}

// ── Memento ─────────────────────────────────────────────────────────────────
// An opaque snapshot of GameWorld's internal state. External code can hold
// and pass mementos but cannot inspect or modify their internals.

#[derive(Debug, Clone)]
pub struct GameMemento {
    // Private fields — only GameWorld can create/read these.
    label:     String,
    pos:       Position,
    hp:        u32,
    max_hp:    u32,
    level:     u32,
    xp:        u32,
    inventory: Inventory,
    quests:    QuestLog,
}

impl GameMemento {
    pub fn label(&self) -> &str { &self.label }
}

impl fmt::Display for GameMemento {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Memento[{}] pos={} hp={}/{} lv={} xp={} inv=[{}] quests=[{}]",
            self.label, self.pos, self.hp, self.max_hp,
            self.level, self.xp, self.inventory, self.quests)
    }
}

// ── Originator (GameWorld) ──────────────────────────────────────────────────

pub struct GameWorld {
    pos:       Position,
    hp:        u32,
    max_hp:    u32,
    level:     u32,
    xp:        u32,
    inventory: Inventory,
    quests:    QuestLog,
}

impl GameWorld {
    pub fn new() -> Self {
        GameWorld {
            pos:       Position { x: 0.0, y: 0.0 },
            hp:        100,
            max_hp:    100,
            level:     1,
            xp:        0,
            inventory: Inventory::new(50),
            quests:    QuestLog::new(),
        }
    }

    // Game actions (mutations of state)
    pub fn move_to(&mut self, x: f32, y: f32) {
        self.pos = Position { x, y };
        println!("  Player moved to {}", self.pos);
    }

    pub fn take_damage(&mut self, dmg: u32) {
        self.hp = self.hp.saturating_sub(dmg);
        println!("  Took {dmg} damage — HP {}/{}", self.hp, self.max_hp);
    }

    pub fn heal(&mut self, amount: u32) {
        self.hp = (self.hp + amount).min(self.max_hp);
        println!("  Healed {amount} — HP {}/{}", self.hp, self.max_hp);
    }

    pub fn gain_xp(&mut self, xp: u32) {
        self.xp += xp;
        let threshold = self.level * 100;
        if self.xp >= threshold {
            self.xp -= threshold;
            self.level += 1;
            self.max_hp += 20;
            self.hp = self.max_hp;
            println!("  LEVEL UP! Now level {} (HP fully restored to {})", self.level, self.max_hp);
        } else {
            println!("  Gained {xp} XP — total {}/{threshold}", self.xp);
        }
    }

    pub fn pick_up(&mut self, item: &str) {
        println!("  Picked up: {item}");
        self.inventory.add_item(item);
    }

    pub fn start_quest(&mut self, name: &str) {
        self.quests.start(name);
        println!("  Quest started: {name}");
    }

    pub fn complete_quest(&mut self) {
        println!("  Quest completed: {:?}", self.quests.active);
        self.quests.complete();
    }

    pub fn is_dead(&self) -> bool { self.hp == 0 }

    pub fn status(&self) {
        println!(
            "  State: pos={} hp={}/{} lv={} xp={} inv=[{}] quests=[{}]",
            self.pos, self.hp, self.max_hp,
            self.level, self.xp, self.inventory, self.quests,
        );
    }

    // ── Memento interface ────────────────────────────────────────────────

    /// Create a named snapshot of the current state.
    pub fn save(&self, label: &str) -> GameMemento {
        GameMemento {
            label:     label.to_string(),
            pos:       self.pos.clone(),
            hp:        self.hp,
            max_hp:    self.max_hp,
            level:     self.level,
            xp:        self.xp,
            inventory: self.inventory.clone(),
            quests:    self.quests.clone(),
        }
    }

    /// Restore state from a memento.
    pub fn restore(&mut self, memento: &GameMemento) {
        self.pos       = memento.pos.clone();
        self.hp        = memento.hp;
        self.max_hp    = memento.max_hp;
        self.level     = memento.level;
        self.xp        = memento.xp;
        self.inventory = memento.inventory.clone();
        self.quests    = memento.quests.clone();
    }
}

// ── Caretaker ───────────────────────────────────────────────────────────────
// Holds a stack of named saves. Does not know what is inside each memento.

pub struct SaveManager {
    saves: Vec<GameMemento>,
}

impl SaveManager {
    pub fn new() -> Self { SaveManager { saves: Vec::new() } }

    pub fn save(&mut self, world: &GameWorld, label: &str) {
        let m = world.save(label);
        println!("  [SaveManager] Saved checkpoint: {label}");
        self.saves.push(m);
    }

    pub fn restore_latest(&mut self, world: &mut GameWorld) -> bool {
        if let Some(m) = self.saves.last() {
            println!("  [SaveManager] Restoring: {}", m.label());
            let m = m.clone();
            world.restore(&m);
            true
        } else {
            println!("  [SaveManager] No saves available.");
            false
        }
    }

    pub fn restore_by_label(&mut self, world: &mut GameWorld, label: &str) -> bool {
        if let Some(idx) = self.saves.iter().position(|m| m.label() == label) {
            let m = self.saves[idx].clone();
            println!("  [SaveManager] Restoring: {}", m.label());
            world.restore(&m);
            true
        } else {
            println!("  [SaveManager] Save '{label}' not found.");
            false
        }
    }

    pub fn list_saves(&self) {
        println!("  [SaveManager] {} save(s):", self.saves.len());
        for m in &self.saves {
            println!("    - {}", m);
        }
    }

    pub fn delete_save(&mut self, label: &str) {
        self.saves.retain(|m| m.label() != label);
        println!("  [SaveManager] Deleted save: {label}");
    }
}

fn main() {
    println!("=== Memento Pattern: RPG Game Save System ===\n");

    let mut world = GameWorld::new();
    let mut saves = SaveManager::new();

    println!("--- Game start ---");
    world.status();
    saves.save(&world, "new_game");

    println!("\n--- Exploring the village ---");
    world.move_to(10.0, 5.0);
    world.start_quest("Find the Lost Amulet");
    world.pick_up("Iron Sword");
    world.pick_up("Health Potion");
    world.gain_xp(30);
    world.status();
    saves.save(&world, "village_checkpoint");

    println!("\n--- Entering the dungeon ---");
    world.move_to(45.0, 80.0);
    world.take_damage(20);
    world.gain_xp(50);
    world.pick_up("Dungeon Key");
    world.status();
    saves.save(&world, "dungeon_entrance");

    println!("\n--- Boss fight goes badly ---");
    world.take_damage(90); // Nearly dead
    world.status();
    if world.is_dead() || world.hp < 15 {
        println!("\n  Player near death — restoring dungeon checkpoint!");
        saves.restore_by_label(&mut world, "dungeon_entrance");
        world.status();
    }

    println!("\n--- Alternative: roll back to village ---");
    saves.restore_by_label(&mut world, "village_checkpoint");
    world.status();

    println!("\n--- Level-up path from village checkpoint ---");
    world.gain_xp(80); // levels up
    world.complete_quest();
    world.move_to(55.0, 95.0);
    world.status();
    saves.save(&world, "pre_final_boss");

    println!("\n--- All saves ---");
    saves.list_saves();

    println!("\n--- Clean up old save ---");
    saves.delete_save("new_game");
    saves.list_saves();
}
