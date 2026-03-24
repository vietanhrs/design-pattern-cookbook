// Mediator — Air Traffic Control
//
// Problem: Multiple aircraft approaching an airport must coordinate runway
// access, communicate weather holds, and handle emergencies — without
// talking to each other directly. The control tower mediates all traffic.
//
// Rust angle: Circular references (aircraft holds tower ref, tower holds
// aircraft refs) require Rc<RefCell<>> for shared mutable ownership. The
// critical pattern: clone the Rc before calling borrow_mut so the immutable
// search borrow on self.aircraft ends before the mutable notify() call.

use std::cell::RefCell;
use std::collections::VecDeque;
use std::rc::Rc;

// ── Domain types ────────────────────────────────────────────────────────────

#[derive(Debug, Clone, PartialEq)]
pub enum WeatherCondition { Clear, Cloudy, Storm, Fog }

impl std::fmt::Display for WeatherCondition {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let s = match self {
            WeatherCondition::Clear  => "CLEAR",
            WeatherCondition::Cloudy => "CLOUDY",
            WeatherCondition::Storm  => "STORM",
            WeatherCondition::Fog    => "FOG",
        };
        write!(f, "{s}")
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum AircraftStatus {
    Enroute,
    Holding,        // Circling, waiting for clearance
    ClearedLand,    // Runway assigned
    OnGround,
    ClearedTakeoff,
}

// ── Aircraft (Colleague) ────────────────────────────────────────────────────

pub struct Aircraft {
    flight_id:   String,
    altitude_ft: u32,
    fuel_min:    u32,
    status:      AircraftStatus,
    inbox:       Vec<String>,
}

impl Aircraft {
    pub fn new(flight_id: &str, altitude_ft: u32, fuel_min: u32) -> Rc<RefCell<Self>> {
        Rc::new(RefCell::new(Aircraft {
            flight_id:   flight_id.to_string(),
            altitude_ft,
            fuel_min,
            status:      AircraftStatus::Enroute,
            inbox:       Vec::new(),
        }))
    }

    pub fn flight_id(&self) -> &str { &self.flight_id }
    pub fn fuel_min(&self) -> u32   { self.fuel_min }
    pub fn status(&self) -> &AircraftStatus { &self.status }

    /// Receive a message from ATC and update status accordingly.
    pub fn receive_atc(&mut self, msg: &str) {
        println!("    [{flight}] ATC: {msg}", flight = self.flight_id);
        self.inbox.push(msg.to_string());
        if msg.contains("cleared to land") {
            self.status = AircraftStatus::ClearedLand;
        } else if msg.contains("hold") || msg.contains("Hold") {
            self.status = AircraftStatus::Holding;
        } else if msg.contains("cleared for takeoff") {
            self.status = AircraftStatus::ClearedTakeoff;
        }
    }
}

// ── Messages sent TO the tower ──────────────────────────────────────────────

pub enum Request {
    RequestLanding  { flight_id: String, fuel_min: u32 },
    RequestTakeoff  { flight_id: String, destination: String },
    VacatedRunway   { flight_id: String },
    DeclareEmergency { flight_id: String, reason: String },
    WeatherUpdate   { condition: WeatherCondition },
}

// ── Control Tower (Mediator) ────────────────────────────────────────────────

struct Runway {
    id:       String,
    occupied: bool,
}

pub struct ControlTower {
    code:          String,
    runways:       Vec<Runway>,
    aircraft:      Vec<Rc<RefCell<Aircraft>>>,
    weather:       WeatherCondition,
    landing_queue: VecDeque<String>,
    takeoff_queue: VecDeque<String>,
}

impl ControlTower {
    pub fn new(code: &str, runway_count: usize) -> Self {
        let runways = (1..=runway_count)
            .map(|i| Runway { id: format!("{code}-RWY{i:02}"), occupied: false })
            .collect();
        ControlTower {
            code: code.to_string(),
            runways,
            aircraft:      Vec::new(),
            weather:       WeatherCondition::Clear,
            landing_queue: VecDeque::new(),
            takeoff_queue: VecDeque::new(),
        }
    }

    pub fn register(&mut self, ac: Rc<RefCell<Aircraft>>) {
        let id = ac.borrow().flight_id().to_string();
        self.log(&format!("{id} checked in with {}", self.code));
        self.aircraft.push(ac);
    }

    /// Route an incoming request from any aircraft.
    pub fn handle(&mut self, req: Request) {
        match req {
            Request::RequestLanding { flight_id, fuel_min } => {
                self.log(&format!("{flight_id} requests landing (fuel {fuel_min}m)"));

                if self.weather == WeatherCondition::Storm {
                    self.notify(&flight_id,
                        "Hold pattern — storm active, expect 20-min delay");
                    self.landing_queue.push_back(flight_id);
                    return;
                }

                if let Some(rwy) = self.free_runway() {
                    self.notify(&flight_id,
                        &format!("Cleared to land on {rwy}, wind 270/12kts"));
                } else {
                    self.landing_queue.push_back(flight_id.clone());
                    if fuel_min < 20 {
                        self.notify(&flight_id,
                            "FUEL CRITICAL — you are priority one, expect runway in 3min");
                    } else {
                        self.notify(&flight_id,
                            "All runways occupied — hold at FL150, expect 10-min delay");
                    }
                }
            }

            Request::RequestTakeoff { flight_id, destination } => {
                self.log(&format!("{flight_id} requests takeoff to {destination}"));
                if let Some(rwy) = self.free_runway() {
                    self.notify(&flight_id,
                        &format!("Cleared for takeoff on {rwy}, fly runway heading"));
                } else {
                    self.takeoff_queue.push_back(flight_id.clone());
                    self.notify(&flight_id, "Hold short — runway occupied, expect 5-min wait");
                }
            }

            Request::VacatedRunway { flight_id } => {
                self.log(&format!("{flight_id} vacated runway"));
                self.release_runway();
                // Landing queue has priority over takeoff
                if let Some(next) = self.landing_queue.pop_front() {
                    if let Some(rwy) = self.free_runway() {
                        self.notify(&next, &format!("Cleared to land on {rwy}"));
                    }
                } else if let Some(next) = self.takeoff_queue.pop_front() {
                    if let Some(rwy) = self.free_runway() {
                        self.notify(&next, &format!("Cleared for takeoff on {rwy}"));
                    }
                }
            }

            Request::DeclareEmergency { flight_id, reason } => {
                self.log(&format!("MAYDAY from {flight_id}: {reason}"));
                // Clear all runways
                for rwy in &mut self.runways { rwy.occupied = false; }

                let rwy = self.runways[0].id.clone();
                self.runways[0].occupied = true;
                self.notify(&flight_id,
                    &format!("EMERGENCY CLEARANCE: {rwy} is yours, all traffic holds"));

                // Tell every other aircraft to hold
                let others: Vec<String> = self.aircraft.iter()
                    .map(|a| a.borrow().flight_id().to_string())
                    .filter(|id| id != &flight_id)
                    .collect();
                for other in others {
                    self.notify(&other, "All aircraft: emergency in progress — hold position");
                }
            }

            Request::WeatherUpdate { condition } => {
                self.log(&format!("Weather update: {condition}"));
                self.weather = condition;
            }
        }
    }

    pub fn status(&self) {
        let occ = self.runways.iter().filter(|r| r.occupied).count();
        println!(
            "  [{}] {}/{} runways occupied | {} landing | {} takeoff queue",
            self.code, occ, self.runways.len(),
            self.landing_queue.len(), self.takeoff_queue.len()
        );
    }

    // ── private helpers ──────────────────────────────────────────────────

    /// Assign the first free runway and return its ID.
    fn free_runway(&mut self) -> Option<String> {
        self.runways.iter_mut()
            .find(|r| !r.occupied)
            .map(|r| { r.occupied = true; r.id.clone() })
    }

    /// Release the first occupied runway.
    fn release_runway(&mut self) {
        if let Some(r) = self.runways.iter_mut().find(|r| r.occupied) {
            r.occupied = false;
        }
    }

    fn notify(&self, flight_id: &str, msg: &str) {
        // Clone the Rc so the immutable borrow of self.aircraft ends
        // before we call borrow_mut() on the aircraft itself.
        let found: Option<Rc<RefCell<Aircraft>>> = self.aircraft.iter()
            .find(|a| a.borrow().flight_id() == flight_id)
            .cloned();

        if let Some(ac) = found {
            ac.borrow_mut().receive_atc(msg);
        }
    }

    fn log(&self, msg: &str) {
        println!("  [{}] {msg}", self.code);
    }
}

fn main() {
    println!("=== Mediator Pattern: Air Traffic Control ===\n");

    let mut tower = ControlTower::new("JFK", 2);

    let ua101 = Aircraft::new("UA101", 8_000, 45);
    let ba272 = Aircraft::new("BA272", 10_000, 60);
    let dl404 = Aircraft::new("DL404", 5_000, 14); // low fuel!
    let sw789 = Aircraft::new("SW789", 0, 0);       // on ground, waiting takeoff

    tower.register(ua101.clone());
    tower.register(ba272.clone());
    tower.register(dl404.clone());
    tower.register(sw789.clone());

    println!("\n--- Normal landing: two aircraft, two runways ---");
    tower.handle(Request::RequestLanding { flight_id: "UA101".into(), fuel_min: 45 });
    tower.handle(Request::RequestLanding { flight_id: "BA272".into(), fuel_min: 60 });
    tower.status();

    println!("\n--- Third aircraft arrives (no runway free) ---");
    tower.handle(Request::RequestLanding { flight_id: "DL404".into(), fuel_min: 14 });
    tower.status();

    println!("\n--- UA101 vacates runway, DL404 gets slot ---");
    tower.handle(Request::VacatedRunway { flight_id: "UA101".into() });
    tower.status();

    println!("\n--- SW789 requests takeoff ---");
    tower.handle(Request::RequestTakeoff {
        flight_id: "SW789".into(),
        destination: "LAX".into(),
    });
    tower.status();

    println!("\n--- Weather deteriorates ---");
    tower.handle(Request::WeatherUpdate { condition: WeatherCondition::Storm });
    let qf001 = Aircraft::new("QF001", 12_000, 55);
    tower.register(qf001.clone());
    tower.handle(Request::RequestLanding { flight_id: "QF001".into(), fuel_min: 55 });
    tower.status();

    println!("\n--- Emergency declared ---");
    let aa911 = Aircraft::new("AA911", 3_000, 5);
    tower.register(aa911.clone());
    tower.handle(Request::DeclareEmergency {
        flight_id: "AA911".into(),
        reason: "Engine fire, hydraulics failing".into(),
    });
    tower.status();

    // Show collected messages for a few aircraft
    println!("\n--- Aircraft inbox summaries ---");
    for ac in [&ua101, &dl404, &aa911] {
        let b = ac.borrow();
        println!("  {} ({:?}): {} message(s)", b.flight_id(), b.status(), b.inbox.len());
    }
}
