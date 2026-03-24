// Facade Pattern — Smart Home Automation
//
// Problem: A smart home controller needs to coordinate multiple subsystems:
// security alarms, lighting zones, HVAC, entertainment, and door locks.
// Each subsystem has its own complex API. Client code for "leaving home" or
// "movie night" mode would be tangled with subsystem details.
//
// Facade provides simple, scenario-oriented methods that orchestrate the
// subsystems in the correct order with the right parameters.
//
// Rust angle: The Facade owns all subsystems (no shared references needed here).
// Subsystems are private implementation details — only the Facade's public API
// is exposed. Rust's module system would make this even cleaner in a real crate.

use std::collections::HashMap;
use std::fmt;

// ── Subsystem: Security ───────────────────────────────────────────────────────

pub struct SecuritySystem {
    armed: bool,
    cameras_recording: bool,
    alarm_triggered: bool,
    pin: String,
}

impl SecuritySystem {
    pub fn new(pin: &str) -> Self {
        SecuritySystem { armed: false, cameras_recording: false, alarm_triggered: false, pin: pin.to_string() }
    }

    pub fn arm_away(&mut self) {
        self.armed = true;
        self.cameras_recording = true;
        println!("  [Security] Armed in AWAY mode. All cameras recording.");
    }

    pub fn arm_stay(&mut self) {
        self.armed = true;
        self.cameras_recording = true;
        println!("  [Security] Armed in STAY mode. Motion sensors active (perimeter only).");
    }

    pub fn disarm(&mut self, pin: &str) -> Result<(), String> {
        if pin != self.pin {
            println!("  [Security] Wrong PIN! Alarm triggered!");
            self.alarm_triggered = true;
            return Err("Invalid PIN".into());
        }
        self.armed = false;
        self.alarm_triggered = false;
        println!("  [Security] Disarmed. Welcome home!");
        Ok(())
    }

    pub fn start_recording(&mut self) {
        self.cameras_recording = true;
        println!("  [Security] Cameras recording (manual start).");
    }

    pub fn status(&self) -> String {
        format!("armed={} recording={} alarm={}", self.armed, self.cameras_recording, self.alarm_triggered)
    }
}

// ── Subsystem: Lighting ───────────────────────────────────────────────────────

#[derive(Debug, Clone)]
pub struct LightZone {
    name: String,
    brightness: u8,  // 0-100
    color_temp: u16, // Kelvin
    on: bool,
}

pub struct LightingSystem {
    zones: HashMap<String, LightZone>,
}

impl LightingSystem {
    pub fn new() -> Self {
        let mut zones = HashMap::new();
        for zone in &["living_room", "bedroom", "kitchen", "hallway", "exterior"] {
            zones.insert(zone.to_string(), LightZone {
                name: zone.to_string(),
                brightness: 0,
                color_temp: 4000,
                on: false,
            });
        }
        LightingSystem { zones }
    }

    pub fn set_zone(&mut self, zone: &str, brightness: u8, kelvin: u16) {
        if let Some(z) = self.zones.get_mut(zone) {
            z.brightness = brightness;
            z.color_temp = kelvin;
            z.on = brightness > 0;
            println!("  [Lighting] {} → {}% @ {}K", zone, brightness, kelvin);
        }
    }

    pub fn all_off(&mut self) {
        for zone in self.zones.values_mut() { zone.on = false; zone.brightness = 0; }
        println!("  [Lighting] All lights OFF.");
    }

    pub fn exterior_on(&mut self) {
        self.set_zone("exterior", 100, 3000);
    }
}

// ── Subsystem: HVAC ───────────────────────────────────────────────────────────

#[derive(Debug, Clone, PartialEq)]
pub enum HvacMode { Off, Heat, Cool, Auto, FanOnly }

impl fmt::Display for HvacMode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            HvacMode::Off     => write!(f, "OFF"),
            HvacMode::Heat    => write!(f, "HEAT"),
            HvacMode::Cool    => write!(f, "COOL"),
            HvacMode::Auto    => write!(f, "AUTO"),
            HvacMode::FanOnly => write!(f, "FAN"),
        }
    }
}

pub struct HvacSystem {
    mode: HvacMode,
    setpoint_c: f32,
    fan_speed: u8,
    eco_mode: bool,
}

impl HvacSystem {
    pub fn new() -> Self {
        HvacSystem { mode: HvacMode::Off, setpoint_c: 21.0, fan_speed: 50, eco_mode: false }
    }

    pub fn set(&mut self, mode: HvacMode, setpoint_c: f32) {
        self.mode = mode;
        self.setpoint_c = setpoint_c;
        println!("  [HVAC] Mode: {} | Setpoint: {:.1}°C", self.mode, self.setpoint_c);
    }

    pub fn set_eco(&mut self, eco: bool) {
        self.eco_mode = eco;
        println!("  [HVAC] Eco mode: {}", if eco { "ON" } else { "OFF" });
    }

    pub fn off(&mut self) {
        self.mode = HvacMode::Off;
        println!("  [HVAC] System OFF.");
    }
}

// ── Subsystem: Entertainment ──────────────────────────────────────────────────

pub struct EntertainmentSystem {
    tv_on: bool,
    receiver_on: bool,
    streaming_service: Option<String>,
    volume: u8,
    hdmi_input: u8,
}

impl EntertainmentSystem {
    pub fn new() -> Self {
        EntertainmentSystem { tv_on: false, receiver_on: false, streaming_service: None, volume: 0, hdmi_input: 1 }
    }

    pub fn power_on_tv(&mut self) {
        self.tv_on = true;
        println!("  [Entertainment] TV ON.");
    }

    pub fn power_on_receiver(&mut self, volume: u8) {
        self.receiver_on = true;
        self.volume = volume;
        println!("  [Entertainment] Receiver ON, volume {}.", volume);
    }

    pub fn select_hdmi(&mut self, input: u8) {
        self.hdmi_input = input;
        println!("  [Entertainment] HDMI input {}.", input);
    }

    pub fn launch_streaming(&mut self, service: &str) {
        self.streaming_service = Some(service.to_string());
        println!("  [Entertainment] Launched {}.", service);
    }

    pub fn all_off(&mut self) {
        self.tv_on = false;
        self.receiver_on = false;
        self.streaming_service = None;
        self.volume = 0;
        println!("  [Entertainment] All devices OFF.");
    }
}

// ── Subsystem: Door Locks ─────────────────────────────────────────────────────

pub struct DoorLocks {
    locked: HashMap<String, bool>,
}

impl DoorLocks {
    pub fn new() -> Self {
        let mut locked = HashMap::new();
        for door in &["front", "back", "garage"] {
            locked.insert(door.to_string(), false);
        }
        DoorLocks { locked }
    }

    pub fn lock_all(&mut self) {
        for (door, locked) in &mut self.locked { *locked = true; println!("  [Locks] {} door LOCKED.", door); }
    }

    pub fn unlock(&mut self, door: &str) {
        if let Some(locked) = self.locked.get_mut(door) {
            *locked = false;
            println!("  [Locks] {} door UNLOCKED.", door);
        }
    }
}

// ── FACADE ────────────────────────────────────────────────────────────────────
// SmartHomeFacade owns all subsystems and exposes high-level "scene" methods.
// Client code calls simple verbs ("leave_home", "movie_night") — no knowledge
// of subsystem sequencing, settings, or APIs is required.

pub struct SmartHomeFacade {
    security:      SecuritySystem,
    lighting:      LightingSystem,
    hvac:          HvacSystem,
    entertainment: EntertainmentSystem,
    locks:         DoorLocks,
    pin:           String,
}

impl SmartHomeFacade {
    pub fn new(security_pin: &str) -> Self {
        SmartHomeFacade {
            security:      SecuritySystem::new(security_pin),
            lighting:      LightingSystem::new(),
            hvac:          HvacSystem::new(),
            entertainment: EntertainmentSystem::new(),
            locks:         DoorLocks::new(),
            pin:           security_pin.to_string(),
        }
    }

    /// "Leaving home" scene: secure everything, eco mode
    pub fn leave_home(&mut self) {
        println!("\n🏠 SCENE: Leave Home");
        self.locks.lock_all();
        self.lighting.all_off();
        self.entertainment.all_off();
        self.hvac.set_eco(true);
        self.hvac.set(HvacMode::Auto, 18.0); // Setback temperature
        self.security.exterior_on();          // Keep exterior lights on
        self.security.arm_away();
        println!("✓ Home secured and in eco mode.\n");
    }

    /// "Arriving home" scene: disarm, welcome lighting, comfortable temp
    pub fn arrive_home(&mut self, pin: &str) -> Result<(), String> {
        println!("\n🏠 SCENE: Arrive Home");
        self.locks.unlock("front");
        self.security.disarm(pin)?;
        self.lighting.set_zone("hallway",    80, 3000);
        self.lighting.set_zone("living_room", 60, 2700);
        self.hvac.set_eco(false);
        self.hvac.set(HvacMode::Auto, 21.0);
        println!("✓ Welcome home!\n");
        Ok(())
    }

    /// "Movie night" scene: dim lights, warm temp, fire up entertainment
    pub fn movie_night(&mut self) {
        println!("\n🎬 SCENE: Movie Night");
        self.lighting.set_zone("living_room",  10, 2200); // Very dim, warm
        self.lighting.set_zone("hallway",       20, 2200);
        self.lighting.set_zone("bedroom",        0, 2700); // Off
        self.hvac.set(HvacMode::Auto, 21.5);
        self.entertainment.power_on_tv();
        self.entertainment.power_on_receiver(40);
        self.entertainment.select_hdmi(2);
        self.entertainment.launch_streaming("Netflix");
        self.security.arm_stay(); // Stay mode: interior motion allowed
        println!("✓ Movie night mode activated. Enjoy!\n");
    }

    /// "Sleep" scene: secure, dim night lights, cool for sleeping
    pub fn sleep_mode(&mut self) {
        println!("\n😴 SCENE: Sleep Mode");
        self.locks.lock_all();
        self.entertainment.all_off();
        self.lighting.all_off();
        self.lighting.set_zone("hallway", 5, 1800); // Night light only
        self.hvac.set(HvacMode::Cool, 19.0);        // Cooler for sleep
        self.security.arm_stay();
        println!("✓ Good night!\n");
    }

    /// "Morning" scene: gradual wake-up
    pub fn good_morning(&mut self) {
        println!("\n☀️  SCENE: Good Morning");
        self.lighting.set_zone("bedroom",    100, 6500); // Bright daylight
        self.lighting.set_zone("kitchen",     80, 5000);
        self.lighting.set_zone("living_room", 70, 5000);
        self.hvac.set(HvacMode::Auto, 21.0);
        println!("✓ Rise and shine!\n");
    }

    /// "Party" scene: vibrant lighting, music
    pub fn party_mode(&mut self) {
        println!("\n🎉 SCENE: Party Mode");
        self.lighting.set_zone("living_room", 80, 3000);
        self.lighting.set_zone("kitchen",     90, 4000);
        self.lighting.set_zone("exterior",   100, 3000);
        self.hvac.set(HvacMode::Cool, 20.0); // Cool for guests
        self.entertainment.power_on_tv();
        self.entertainment.power_on_receiver(65);
        self.entertainment.select_hdmi(3);
        self.entertainment.launch_streaming("Spotify");
        println!("✓ Let's party!\n");
    }
}

fn main() {
    println!("=== Facade Pattern: Smart Home Automation ===");

    let mut home = SmartHomeFacade::new("1234");

    // Day in the life
    home.good_morning();
    home.leave_home();

    // Arrive back — wrong pin first
    println!("--- Arriving home (wrong PIN) ---");
    let _ = home.arrive_home("9999");

    // Correct pin
    home.arrive_home("1234").expect("correct PIN should succeed");
    home.movie_night();
    home.sleep_mode();

    // Weekend
    home.good_morning();
    home.party_mode();
}
