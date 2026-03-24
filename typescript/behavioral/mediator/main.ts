/**
 * Mediator Pattern — Air Traffic Control System
 *
 * Problem: Multiple aircraft need to coordinate landing/takeoff sequences,
 * runway access, and gate assignments. If aircraft communicated directly with
 * each other, every new aircraft would need references to all others — an
 * O(n²) coupling explosion. Any coordination rule change would require
 * updating every aircraft class.
 *
 * Solution: A ControlTower mediator is the single coordination point.
 * Aircraft only communicate with the tower; the tower enforces rules,
 * assigns runways, sequences traffic, and broadcasts alerts. Adding a new
 * aircraft type requires no changes to existing aircraft or the tower interface.
 */

// ── Event types flowing through the mediator ─────────────────────────────────

type AircraftStatus = "approaching" | "holding" | "landing" | "taxiing" | "at-gate" | "departing" | "airborne" | "emergency";

interface AircraftInfo {
  readonly callsign: string;
  readonly type: "commercial" | "cargo" | "private" | "military";
  readonly fuelMinutes: number;    // remaining fuel expressed as flight minutes
  status: AircraftStatus;
  assignedRunway?: string;
  assignedGate?: string;
}

// ── Mediator interface ────────────────────────────────────────────────────────

interface ControlTower {
  register(aircraft: Aircraft): void;
  requestLanding(aircraft: Aircraft): boolean;
  requestTakeoff(aircraft: Aircraft): boolean;
  declareEmergency(aircraft: Aircraft, reason: string): void;
  reportStatus(aircraft: Aircraft, status: AircraftStatus): void;
  broadcast(message: string, exclude?: Aircraft): void;
}

// ── Component base class ──────────────────────────────────────────────────────

abstract class Aircraft {
  protected info: AircraftInfo;
  private tower: ControlTower | null = null;

  constructor(callsign: string, type: AircraftInfo["type"], fuelMinutes: number) {
    this.info = { callsign, type, fuelMinutes, status: "approaching" };
  }

  connectTower(tower: ControlTower): void {
    this.tower = tower;
    tower.register(this);
  }

  getInfo(): Readonly<AircraftInfo> {
    return this.info;
  }

  get callsign(): string {
    return this.info.callsign;
  }

  // Aircraft-initiated actions — all routed through mediator
  requestLanding(): void {
    if (!this.tower) throw new Error("Not connected to tower");
    console.log(`  [${this.callsign}] Requesting landing clearance`);
    const cleared = this.tower.requestLanding(this);
    if (!cleared) {
      console.log(`  [${this.callsign}] Landing denied — entering holding pattern`);
      this.info.status = "holding";
    }
  }

  requestTakeoff(): void {
    if (!this.tower) throw new Error("Not connected to tower");
    console.log(`  [${this.callsign}] Requesting takeoff clearance`);
    const cleared = this.tower.requestTakeoff(this);
    if (!cleared) {
      console.log(`  [${this.callsign}] Takeoff denied — holding at gate`);
    }
  }

  declareEmergency(reason: string): void {
    if (!this.tower) throw new Error("Not connected to tower");
    console.log(`  [${this.callsign}] MAYDAY MAYDAY MAYDAY — ${reason}`);
    this.tower.declareEmergency(this, reason);
  }

  // Tower-initiated actions — called by the mediator
  abstract receiveMessage(from: string, message: string): void;
  abstract assignRunway(runway: string): void;
  abstract assignGate(gate: string): void;
}

// ── Concrete Aircraft types ───────────────────────────────────────────────────

class CommercialFlight extends Aircraft {
  constructor(callsign: string, fuelMinutes: number) {
    super(callsign, "commercial", fuelMinutes);
  }

  receiveMessage(from: string, message: string): void {
    console.log(`  [${this.callsign}] Tower: "${message}"`);
  }

  assignRunway(runway: string): void {
    this.info.assignedRunway = runway;
    this.info.status = "landing";
    console.log(`  [${this.callsign}] Cleared to land on runway ${runway}. Descending.`);
  }

  assignGate(gate: string): void {
    this.info.assignedGate = gate;
    this.info.status = "taxiing";
    console.log(`  [${this.callsign}] Assigned gate ${gate}. Taxiing.`);
  }
}

class CargoFlight extends Aircraft {
  constructor(callsign: string, fuelMinutes: number) {
    super(callsign, "cargo", fuelMinutes);
  }

  receiveMessage(from: string, message: string): void {
    console.log(`  [${this.callsign}] Cargo received from ${from}: "${message}"`);
  }

  assignRunway(runway: string): void {
    this.info.assignedRunway = runway;
    this.info.status = "landing";
    console.log(`  [${this.callsign}] Cargo flight cleared for runway ${runway}`);
  }

  assignGate(gate: string): void {
    this.info.assignedGate = gate;
    this.info.status = "taxiing";
    console.log(`  [${this.callsign}] Cargo bay ${gate} confirmed`);
  }
}

class PrivatePlane extends Aircraft {
  constructor(callsign: string, fuelMinutes: number) {
    super(callsign, "private", fuelMinutes);
  }

  receiveMessage(from: string, message: string): void {
    console.log(`  [${this.callsign}] Acknowledged: "${message}"`);
  }

  assignRunway(runway: string): void {
    this.info.assignedRunway = runway;
    this.info.status = "landing";
    console.log(`  [${this.callsign}] Private aircraft cleared — runway ${runway}`);
  }

  assignGate(gate: string): void {
    this.info.assignedGate = gate;
    this.info.status = "taxiing";
    console.log(`  [${this.callsign}] Parking spot ${gate} confirmed`);
  }
}

// ── Concrete Mediator — the Control Tower ────────────────────────────────────

interface Runway {
  id: string;
  occupied: boolean;
  length: number;   // metres — longer for cargo
}

class AirportControlTower implements ControlTower {
  private readonly aircraft = new Map<string, Aircraft>();
  private readonly runways: Runway[];
  private readonly availableGates: string[];

  constructor(runwayIds: string[], gateIds: string[]) {
    this.runways = runwayIds.map((id, i) => ({
      id,
      occupied: false,
      length: i === 0 ? 3500 : 2800,   // first runway longer for cargo
    }));
    this.availableGates = [...gateIds];
  }

  register(aircraft: Aircraft): void {
    this.aircraft.set(aircraft.callsign, aircraft);
    console.log(`[Tower] Registered ${aircraft.callsign} (${aircraft.getInfo().type})`);
  }

  requestLanding(aircraft: Aircraft): boolean {
    const info = aircraft.getInfo();

    // Emergency priority — always clear a runway immediately
    if (info.status === "emergency") {
      return this.clearForEmergencyLanding(aircraft);
    }

    // Find a free runway (cargo needs the long runway)
    const runway = this.runways.find(
      (r) => !r.occupied && (info.type !== "cargo" || r.length >= 3500)
    );

    if (!runway) {
      console.log(`[Tower] No runway available for ${aircraft.callsign} — directing to hold`);
      this.broadcast(`All traffic: ${aircraft.callsign} entering holding pattern. Expect delays.`);
      return false;
    }

    runway.occupied = true;
    aircraft.assignRunway(runway.id);

    // Schedule runway release after "landing" (simulated)
    setTimeout(() => {
      runway.occupied = false;
      console.log(`[Tower] Runway ${runway.id} now free`);
      this.processHoldingAircraft();
    }, 100);

    return true;
  }

  requestTakeoff(aircraft: Aircraft): boolean {
    const runway = this.runways.find((r) => !r.occupied);
    if (!runway) {
      aircraft.receiveMessage("Tower", "Hold position. Awaiting runway clearance.");
      return false;
    }

    runway.occupied = true;
    aircraft.getInfo().status = "departing";
    aircraft.receiveMessage("Tower", `Cleared for takeoff on runway ${runway.id}. Wind 270° at 12 knots.`);
    console.log(`[Tower] ${aircraft.callsign} cleared for takeoff on ${runway.id}`);

    setTimeout(() => {
      runway.occupied = false;
      aircraft.getInfo().status = "airborne";
      console.log(`[Tower] Runway ${runway.id} clear — ${aircraft.callsign} airborne`);
    }, 80);

    return true;
  }

  declareEmergency(aircraft: Aircraft, reason: string): void {
    aircraft.getInfo().status = "emergency";
    console.log(`\n[Tower] *** EMERGENCY *** ${aircraft.callsign}: ${reason}`);

    // Notify all other aircraft to hold / clear the area
    this.broadcast(
      `ATTENTION ALL TRAFFIC: ${aircraft.callsign} declared emergency (${reason}). All aircraft hold position.`,
      aircraft
    );

    // Immediately clear a runway — preempt if necessary
    const cleared = this.clearForEmergencyLanding(aircraft);
    if (!cleared) {
      // Force-clear the shortest runway
      const runway = this.runways[this.runways.length - 1];
      runway.occupied = false;
      aircraft.assignRunway(runway.id);
      console.log(`[Tower] Runway ${runway.id} forcibly cleared for emergency`);
    }
  }

  reportStatus(aircraft: Aircraft, status: AircraftStatus): void {
    aircraft.getInfo().status = status;
    console.log(`[Tower] ${aircraft.callsign} status updated: ${status}`);

    if (status === "at-gate") {
      // Release the runway assigned to this aircraft
      const runway = this.runways.find((r) => r.id === aircraft.getInfo().assignedRunway);
      if (runway) runway.occupied = false;
    }
  }

  broadcast(message: string, exclude?: Aircraft): void {
    console.log(`[Tower → ALL] ${message}`);
    for (const [callsign, ac] of this.aircraft) {
      if (ac !== exclude) {
        ac.receiveMessage("Tower", message);
      }
    }
  }

  // Internal helpers ──────────────────────────────────────────────────────────

  private clearForEmergencyLanding(aircraft: Aircraft): boolean {
    const runway = this.runways.find((r) => !r.occupied);
    if (!runway) return false;

    runway.occupied = true;
    aircraft.assignRunway(runway.id);
    console.log(`[Tower] Emergency clearance: runway ${runway.id} assigned to ${aircraft.callsign}`);
    return true;
  }

  private processHoldingAircraft(): void {
    // Find aircraft with lowest fuel first (priority queue behaviour)
    const holding = [...this.aircraft.values()]
      .filter((a) => a.getInfo().status === "holding")
      .sort((a, b) => a.getInfo().fuelMinutes - b.getInfo().fuelMinutes);

    if (holding.length > 0) {
      const next = holding[0];
      console.log(`[Tower] Runway available — calling ${next.callsign} out of hold`);
      next.receiveMessage("Tower", "Runway available. Resume approach.");
      next.getInfo().status = "approaching";
      this.requestLanding(next);
    }
  }

  assignGate(aircraft: Aircraft): void {
    const gate = this.availableGates.shift();
    if (gate) {
      aircraft.assignGate(gate);
    } else {
      aircraft.receiveMessage("Tower", "No gates available. Hold on taxiway.");
    }
  }

  releaseGate(gate: string): void {
    this.availableGates.push(gate);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

async function main() {
  console.log("=== Airport Control Tower — Mediator Pattern ===\n");

  const tower = new AirportControlTower(
    ["28L", "28R", "10C"],             // runway IDs
    ["A1", "A2", "A3", "B1", "C1"]    // gate IDs
  );

  // Create aircraft and connect to tower
  const ba247   = new CommercialFlight("BA247",  45);   // 45 min fuel
  const fedex11 = new CargoFlight("FDX11",     120);   // plenty of fuel
  const n520wp  = new PrivatePlane("N520WP",    15);   // low fuel — priority!
  const ua88    = new CommercialFlight("UA88",   60);

  ba247.connectTower(tower);
  fedex11.connectTower(tower);
  n520wp.connectTower(tower);
  ua88.connectTower(tower);

  console.log("\n--- Scenario 1: Normal landing sequence ---");
  ba247.requestLanding();
  fedex11.requestLanding();

  await new Promise((r) => setTimeout(r, 120)); // let runway timers fire

  console.log("\n--- Scenario 2: Low-fuel private plane gets priority ---");
  n520wp.requestLanding();

  console.log("\n--- Scenario 3: All runways busy — UA88 enters hold ---");
  // Occupy both available runways
  tower.broadcast("Runways temporarily at capacity.");
  ua88.requestLanding();

  await new Promise((r) => setTimeout(r, 120));

  console.log("\n--- Scenario 4: Emergency declaration ---");
  const mayday = new CommercialFlight("SQ321", 5);
  mayday.connectTower(tower);
  mayday.declareEmergency("Engine 2 failure, hydraulic warning");

  await new Promise((r) => setTimeout(r, 50));

  console.log("\n--- Scenario 5: Gate assignment after landing ---");
  tower.assignGate(ba247);
  tower.assignGate(fedex11);

  console.log("\n--- Scenario 6: Departure ---");
  ba247.getInfo().status = "at-gate";
  ua88.requestTakeoff();

  await new Promise((r) => setTimeout(r, 150));
  console.log("\nDemo complete.");
}

main().catch(console.error);
