/**
 * Flyweight Pattern — Map Marker Rendering System
 *
 * Problem: A mapping application renders 100,000+ map markers. Each marker
 * has a type (restaurant, hotel, gas-station, etc.) with an associated icon,
 * color, and size. Storing this shared data in every marker instance wastes
 * gigabytes of memory.
 *
 * Solution: Separate intrinsic state (shared, immutable: icon, color, size)
 * from extrinsic state (unique per instance: latitude, longitude, label).
 * The factory returns a shared flyweight for each marker type. Memory usage
 * drops from O(N × shared_data) to O(N + unique_types).
 */

// ── Intrinsic state (shared, stored once in the flyweight) ───────────────────

interface MarkerStyle {
  readonly iconUrl: string;
  readonly color: string;         // hex
  readonly width: number;         // px
  readonly height: number;        // px
  readonly anchorX: number;       // pixel offset for pin tip
  readonly anchorY: number;
  readonly zIndex: number;
}

type MarkerType =
  | "restaurant"
  | "hotel"
  | "gas-station"
  | "hospital"
  | "airport"
  | "parking"
  | "atm"
  | "coffee";

// ── Flyweight (intrinsic state + behavior) ────────────────────────────────────

class MarkerFlyweight {
  constructor(
    readonly type: MarkerType,
    readonly style: Readonly<MarkerStyle>
  ) {}

  /**
   * Render accepts extrinsic state as a parameter.
   * The flyweight itself remains stateless and shareable.
   */
  render(lat: number, lng: number, label: string, visible: boolean): void {
    if (!visible) return;
    console.log(
      `[Render] ${this.type.padEnd(12)} @ (${lat.toFixed(4)}, ${lng.toFixed(4)}) ` +
      `"${label}" | color:${this.style.color} ${this.style.width}×${this.style.height}px`
    );
  }

  getMemoryFootprint(): number {
    // Approximate: icon URL + color + 4 numbers + 1 number (zIndex)
    return Buffer.byteLength(this.style.iconUrl + this.style.color, "utf8") + 7 * 8;
  }
}

// ── Flyweight Factory ─────────────────────────────────────────────────────────

class MarkerFlyweightFactory {
  private readonly flyweights = new Map<MarkerType, MarkerFlyweight>();

  private readonly styleConfig: Record<MarkerType, MarkerStyle> = {
    restaurant: { iconUrl: "/icons/restaurant.svg", color: "#E74C3C", width: 32, height: 40, anchorX: 16, anchorY: 40, zIndex: 5 },
    hotel:       { iconUrl: "/icons/hotel.svg",      color: "#3498DB", width: 32, height: 40, anchorX: 16, anchorY: 40, zIndex: 4 },
    "gas-station":{ iconUrl: "/icons/gas.svg",        color: "#2ECC71", width: 28, height: 36, anchorX: 14, anchorY: 36, zIndex: 3 },
    hospital:    { iconUrl: "/icons/hospital.svg",   color: "#E91E63", width: 36, height: 44, anchorX: 18, anchorY: 44, zIndex: 8 },
    airport:     { iconUrl: "/icons/airport.svg",    color: "#9B59B6", width: 40, height: 48, anchorX: 20, anchorY: 48, zIndex: 6 },
    parking:     { iconUrl: "/icons/parking.svg",    color: "#1ABC9C", width: 28, height: 36, anchorX: 14, anchorY: 36, zIndex: 2 },
    atm:         { iconUrl: "/icons/atm.svg",        color: "#F39C12", width: 26, height: 34, anchorX: 13, anchorY: 34, zIndex: 3 },
    coffee:      { iconUrl: "/icons/coffee.svg",     color: "#795548", width: 30, height: 38, anchorX: 15, anchorY: 38, zIndex: 5 },
  };

  getFlyweight(type: MarkerType): MarkerFlyweight {
    let flyweight = this.flyweights.get(type);
    if (!flyweight) {
      flyweight = new MarkerFlyweight(type, this.styleConfig[type]);
      this.flyweights.set(type, flyweight);
      console.log(`[Factory] Created new flyweight for: ${type}`);
    }
    // Returned from cache — no new object created
    return flyweight;
  }

  getCreatedCount(): number {
    return this.flyweights.size;
  }

  listFlyweights(): MarkerType[] {
    return [...this.flyweights.keys()];
  }
}

// ── Context (extrinsic state — one per map marker) ────────────────────────────

class MapMarker {
  constructor(
    // Reference to the shared flyweight — not a copy
    private readonly flyweight: MarkerFlyweight,
    // Extrinsic state — unique to each marker instance
    public lat: number,
    public lng: number,
    public label: string,
    public visible = true
  ) {}

  render(): void {
    this.flyweight.render(this.lat, this.lng, this.label, this.visible);
  }

  get type(): MarkerType {
    return this.flyweight.type;
  }

  // Context stores only extrinsic state: ~3 numbers + 1 string + 1 bool
  getMemoryFootprint(): number {
    return 3 * 8 + Buffer.byteLength(this.label, "utf8") + 1;
  }
}

// ── Map canvas that manages markers ──────────────────────────────────────────

class MapCanvas {
  private readonly factory = new MarkerFlyweightFactory();
  private readonly markers: MapMarker[] = [];

  addMarker(type: MarkerType, lat: number, lng: number, label: string): MapMarker {
    // Get or create the shared flyweight
    const flyweight = this.factory.getFlyweight(type);
    const marker = new MapMarker(flyweight, lat, lng, label);
    this.markers.push(marker);
    return marker;
  }

  renderVisible(bounds?: { minLat: number; maxLat: number; minLng: number; maxLng: number }): void {
    let rendered = 0;
    for (const marker of this.markers) {
      if (bounds) {
        // Viewport culling: skip markers outside the current map view
        if (
          marker.lat < bounds.minLat || marker.lat > bounds.maxLat ||
          marker.lng < bounds.minLng || marker.lng > bounds.maxLng
        ) {
          continue;
        }
      }
      marker.render();
      rendered++;
    }
    console.log(`[Canvas] Rendered ${rendered}/${this.markers.length} markers`);
  }

  memoryReport(): void {
    const flyweightCount = this.factory.getCreatedCount();
    const flyweightMemory = [...this.factory.listFlyweights()].reduce((sum, type) => {
      return sum + this.factory.getFlyweight(type).getMemoryFootprint();
    }, 0);

    const contextMemory = this.markers.reduce((sum, m) => sum + m.getMemoryFootprint(), 0);

    const naiveMemory = this.markers.reduce((sum, m) => {
      return sum + m.getMemoryFootprint() + this.factory.getFlyweight(m.type).getMemoryFootprint();
    }, 0);

    console.log("\n=== Memory Report ===");
    console.log(`Markers:             ${this.markers.length.toLocaleString()}`);
    console.log(`Unique flyweights:   ${flyweightCount}`);
    console.log(`Flyweight memory:    ${flyweightMemory} B (shared once)`);
    console.log(`Context memory:      ${(contextMemory / 1024).toFixed(1)} KB (per-marker)`);
    console.log(`Flyweight total:     ${((flyweightMemory + contextMemory) / 1024).toFixed(1)} KB`);
    console.log(`Without flyweight:   ${(naiveMemory / 1024).toFixed(1)} KB`);
    console.log(`Memory saved:        ${(((naiveMemory - flyweightMemory - contextMemory) / naiveMemory) * 100).toFixed(1)}%`);
  }
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function main() {
  const map = new MapCanvas();

  // Simulate loading POI data for a city
  const types: MarkerType[] = ["restaurant", "hotel", "gas-station", "hospital", "airport", "parking", "atm", "coffee"];
  const cityCenter = { lat: 45.5231, lng: -122.6765 }; // Portland, OR

  const MARKER_COUNT = 10_000;
  console.log(`[Demo] Adding ${MARKER_COUNT.toLocaleString()} map markers...`);

  for (let i = 0; i < MARKER_COUNT; i++) {
    const type = types[Math.floor(Math.random() * types.length)];
    const lat = cityCenter.lat + (Math.random() - 0.5) * 0.2;
    const lng = cityCenter.lng + (Math.random() - 0.5) * 0.2;
    const label = `${type.charAt(0).toUpperCase() + type.slice(1)} #${i + 1}`;
    map.addMarker(type, lat, lng, label);
  }

  // Render only markers in a viewport
  console.log("\n=== Rendering viewport (downtown area) ===");
  map.renderVisible({
    minLat: 45.515,
    maxLat: 45.530,
    minLng: -122.685,
    maxLng: -122.670,
  });

  // Memory comparison
  map.memoryReport();

  // Demonstrate flyweight reuse — all markers of the same type share one flyweight
  console.log(`\n[Demo] Flyweights created: ${types.length} (one per type)`);
  console.log(`[Demo] Markers created: ${MARKER_COUNT.toLocaleString()} (each with its own position/label)`);
}

main();
