// Flyweight Pattern — Particle System for a Game Engine
//
// Problem: A particle system in a game might have hundreds of thousands of
// particles. Each particle has intrinsic state (shared: texture, color, shape)
// and extrinsic state (unique per particle: position, velocity, lifetime).
// Storing full data per particle wastes enormous memory.
//
// Flyweight: Share the intrinsic state (ParticleType) across all particles
// of that type. Each particle stores only a reference/ID to the shared data.
//
// Rust angle: Shared immutable data is a great use case for Rc<T> (single-thread)
// or Arc<T> (multi-thread). Rc<ParticleType> clones the reference count cheaply,
// not the data. We use a factory that caches flyweight instances by key.

use std::collections::HashMap;
use std::rc::Rc;

// ── Intrinsic state (shared, immutable) ───────────────────────────────────────
// This data is identical for all particles of the same type.
// By sharing it via Rc, we avoid storing it N times.

#[derive(Debug, Clone)]
pub struct ParticleType {
    name: String,
    texture_id: u32,
    color: (u8, u8, u8, u8), // RGBA
    base_size: f32,
    blend_mode: BlendMode,
    physics: PhysicsProfile,
}

#[derive(Debug, Clone)]
pub enum BlendMode { Additive, Alpha, Multiply }

#[derive(Debug, Clone)]
pub struct PhysicsProfile {
    pub gravity_scale: f32,
    pub drag: f32,
    pub bounciness: f32,
}

impl ParticleType {
    fn new(
        name: &str, texture_id: u32, color: (u8, u8, u8, u8),
        base_size: f32, blend_mode: BlendMode, physics: PhysicsProfile,
    ) -> Rc<Self> {
        Rc::new(ParticleType { name: name.to_string(), texture_id, color, base_size, blend_mode, physics })
    }

    fn memory_size(&self) -> usize {
        // Approximate: string + u32 + 4 bytes color + f32 + enums + physics
        std::mem::size_of::<ParticleType>() + self.name.len()
    }
}

// ── Extrinsic state (unique per particle) ────────────────────────────────────
// Only this data is stored per-particle. The type is referenced, not copied.

#[derive(Debug, Clone)]
pub struct Particle {
    // Rc<ParticleType>: cheap shared reference, not a copy of the type data
    particle_type: Rc<ParticleType>,
    // Extrinsic state — unique to each instance
    x: f32,
    y: f32,
    z: f32,
    vx: f32,
    vy: f32,
    vz: f32,
    lifetime: f32,     // seconds remaining
    age: f32,          // seconds elapsed
    scale: f32,        // per-particle scale modifier
    rotation: f32,     // radians
}

impl Particle {
    fn new(
        particle_type: Rc<ParticleType>,
        x: f32, y: f32, z: f32,
        vx: f32, vy: f32, vz: f32,
        lifetime: f32, scale: f32,
    ) -> Self {
        Particle { particle_type, x, y, z, vx, vy, vz, lifetime, age: 0.0, scale, rotation: 0.0 }
    }

    /// Update position and age by dt seconds
    fn update(&mut self, dt: f32) {
        let gravity = -9.8 * self.particle_type.physics.gravity_scale;
        self.vy += gravity * dt;
        self.vx *= 1.0 - self.particle_type.physics.drag * dt;
        self.vy *= 1.0 - self.particle_type.physics.drag * dt;

        self.x += self.vx * dt;
        self.y += self.vy * dt;
        self.z += self.vz * dt;
        self.age += dt;
        self.rotation += dt * 2.0;
    }

    fn is_alive(&self) -> bool { self.age < self.lifetime }

    fn alpha(&self) -> f32 {
        // Fade out over last 20% of lifetime
        let t = self.age / self.lifetime;
        if t > 0.8 { (1.0 - t) / 0.2 } else { 1.0 }
    }

    fn effective_size(&self) -> f32 {
        self.particle_type.base_size * self.scale
    }

    fn render(&self) {
        let (r, g, b, _) = self.particle_type.color;
        println!(
            "  [{:>10}] pos=({:>6.1},{:>6.1},{:>6.1}) size={:.2} alpha={:.2} tex={} color=#{:02X}{:02X}{:02X}",
            self.particle_type.name,
            self.x, self.y, self.z,
            self.effective_size(), self.alpha(),
            self.particle_type.texture_id,
            r, g, b,
        );
    }

    /// Size of per-particle storage (just the Rc pointer + extrinsic data)
    fn instance_size() -> usize {
        std::mem::size_of::<Particle>()
    }
}

// ── Flyweight Factory ─────────────────────────────────────────────────────────
// Caches ParticleType instances by name. Multiple particles share the same
// Rc<ParticleType>, so intrinsic data is stored only once regardless of
// how many particles of that type exist.

pub struct ParticleTypeFactory {
    cache: HashMap<String, Rc<ParticleType>>,
}

impl ParticleTypeFactory {
    pub fn new() -> Self {
        let mut factory = ParticleTypeFactory { cache: HashMap::new() };
        factory.register_defaults();
        factory
    }

    fn register_defaults(&mut self) {
        self.register(ParticleType::new(
            "fire", 101,
            (255, 100, 20, 200),
            8.0, BlendMode::Additive,
            PhysicsProfile { gravity_scale: -0.2, drag: 0.05, bounciness: 0.0 },
        ));
        self.register(ParticleType::new(
            "smoke", 102,
            (120, 120, 120, 160),
            12.0, BlendMode::Alpha,
            PhysicsProfile { gravity_scale: -0.05, drag: 0.3, bounciness: 0.0 },
        ));
        self.register(ParticleType::new(
            "spark", 103,
            (255, 220, 50, 255),
            2.0, BlendMode::Additive,
            PhysicsProfile { gravity_scale: 1.0, drag: 0.01, bounciness: 0.6 },
        ));
        self.register(ParticleType::new(
            "water_droplet", 104,
            (100, 180, 255, 200),
            3.0, BlendMode::Alpha,
            PhysicsProfile { gravity_scale: 1.0, drag: 0.02, bounciness: 0.4 },
        ));
        self.register(ParticleType::new(
            "explosion_debris", 105,
            (80, 60, 50, 255),
            5.0, BlendMode::Multiply,
            PhysicsProfile { gravity_scale: 1.0, drag: 0.1, bounciness: 0.3 },
        ));
        self.register(ParticleType::new(
            "magic_dust", 106,
            (180, 100, 255, 220),
            4.0, BlendMode::Additive,
            PhysicsProfile { gravity_scale: -0.1, drag: 0.15, bounciness: 0.0 },
        ));
    }

    fn register(&mut self, ptype: Rc<ParticleType>) {
        self.cache.insert(ptype.name.clone(), ptype);
    }

    /// Get or create a particle type. Rc::clone() is O(1) — just increments refcount.
    pub fn get(&self, name: &str) -> Option<Rc<ParticleType>> {
        self.cache.get(name).map(Rc::clone)
    }

    pub fn type_count(&self) -> usize { self.cache.len() }

    pub fn total_type_memory(&self) -> usize {
        self.cache.values().map(|t| t.memory_size()).sum()
    }
}

// ── Particle System ────────────────────────────────────────────────────────────

pub struct ParticleSystem {
    particles: Vec<Particle>,
    factory: ParticleTypeFactory,
}

impl ParticleSystem {
    pub fn new() -> Self {
        ParticleSystem { particles: Vec::new(), factory: ParticleTypeFactory::new() }
    }

    pub fn emit(
        &mut self, type_name: &str,
        x: f32, y: f32, z: f32,
        vx: f32, vy: f32, vz: f32,
        lifetime: f32, scale: f32,
    ) {
        if let Some(ptype) = self.factory.get(type_name) {
            // Rc::clone() here: O(1) reference count increment, not a data copy
            self.particles.push(Particle::new(ptype, x, y, z, vx, vy, vz, lifetime, scale));
        } else {
            eprintln!("Unknown particle type: {}", type_name);
        }
    }

    pub fn emit_burst(&mut self, type_name: &str, count: usize, origin: (f32, f32, f32)) {
        for i in 0..count {
            let angle = (i as f32 / count as f32) * std::f32::consts::TAU;
            let speed = 5.0 + (i % 3) as f32 * 2.0;
            let (ox, oy, oz) = origin;
            self.emit(
                type_name,
                ox, oy, oz,
                angle.cos() * speed,
                angle.sin() * speed + 3.0,
                0.0,
                1.5 + (i % 4) as f32 * 0.3,
                0.5 + (i % 5) as f32 * 0.2,
            );
        }
    }

    pub fn update(&mut self, dt: f32) {
        for p in &mut self.particles { p.update(dt); }
        self.particles.retain(|p| p.is_alive());
    }

    pub fn render(&self) {
        for p in &self.particles { p.render(); }
    }

    pub fn particle_count(&self) -> usize { self.particles.len() }

    pub fn memory_report(&self) {
        let n = self.particles.len();
        let type_mem = self.factory.total_type_memory();
        let instance_mem = n * Particle::instance_size();
        let naive_mem = n * (Particle::instance_size() + type_mem / self.factory.type_count().max(1));

        println!("\n=== Memory Report ===");
        println!("  Particle count     : {}", n);
        println!("  Shared types       : {} (total {} bytes)", self.factory.type_count(), type_mem);
        println!("  Instance data/particle: {} bytes", Particle::instance_size());
        println!("  Total (flyweight)  : {} bytes ({:.2} KB)", instance_mem + type_mem, (instance_mem + type_mem) as f64 / 1024.0);
        println!("  Total (naive/no FW): ~{} bytes ({:.2} KB)", naive_mem, naive_mem as f64 / 1024.0);
        if naive_mem > 0 {
            println!("  Memory saved       : ~{:.1}%", (1.0 - (instance_mem + type_mem) as f64 / naive_mem as f64) * 100.0);
        }
    }
}

fn main() {
    println!("=== Flyweight Pattern: Game Particle System ===\n");

    let mut system = ParticleSystem::new();

    // Explosion effect: fire + sparks + debris
    println!("--- Explosion at (10, 0, 5) ---");
    system.emit_burst("fire",             30, (10.0, 0.0, 5.0));
    system.emit_burst("spark",            50, (10.0, 0.0, 5.0));
    system.emit_burst("explosion_debris", 20, (10.0, 0.0, 5.0));
    system.emit_burst("smoke",            15, (10.0, 2.0, 5.0));

    // Waterfall at a different location
    println!("\n--- Waterfall at (-5, 10, 0) ---");
    system.emit_burst("water_droplet", 80, (-5.0, 10.0, 0.0));

    // Magic spell
    println!("\n--- Magic spell at (0, 0, 0) ---");
    system.emit_burst("magic_dust", 40, (0.0, 0.0, 0.0));

    println!("\n--- Rendering {} particles (first 8) ---", system.particle_count());
    for p in system.particles.iter().take(8) { p.render(); }

    // Simulate a few frames
    println!("\n--- Simulating 3 frames (dt=0.016s each) ---");
    for _ in 0..3 { system.update(0.016); }
    println!("Alive after 3 frames: {}", system.particle_count());

    system.memory_report();

    println!("\n--- RC reference count demonstration ---");
    let factory = &system.factory;
    let t1 = factory.get("fire").unwrap();
    let t2 = factory.get("fire").unwrap();
    // Both t1 and t2 point to the SAME allocation
    println!("fire Rc strong count: {}", Rc::strong_count(&t1));
    println!("t1 and t2 same ptr: {}", Rc::ptr_eq(&t1, &t2));
}
