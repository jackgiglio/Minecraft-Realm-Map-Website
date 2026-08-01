#!/usr/bin/env python3
"""
Minecraft Realm Map Website - Architecture Overview

This document describes the system architecture, data flow, and technical 
implementation details.
"""

# ==============================================================================
# SYSTEM ARCHITECTURE
# ==============================================================================

"""
┌─────────────────────────────────────────────────────────────────┐
│                    MINECRAFT REALM MAP SYSTEM                   │
└─────────────────────────────────────────────────────────────────┘

LAYER 1: MINECRAFT WORLD FILES (On Disk)
  │
  ├─ world/region/*.mca          [Region files - binary format]
  │  ├─ r.0.0.mca               [32x32 chunk grid]
  │  ├─ r.0.1.mca               [GZip compressed data]
  │  └─ r.1.0.mca               [Sector-based layout]
  │
  └─ world/leveldat             [World metadata]

         ↓ File Watcher (Watchdog)

LAYER 2: BACKEND SERVER (Python/Flask)
  │
  ├─ main.py                     [Flask REST API]
  │  ├─ GET /                    [Serve HTML interface]
  │  ├─ GET /api/status          [World status & last update]
  │  ├─ GET /api/map             [PNG heightmap image]
  │  └─ GET /api/chunks          [List of regions]
  │
  ├─ world_parser.py             [World file parsing]
  │  ├─ RegionParser             [Read .mca files]
  │  ├─ HeightmapExtractor       [Extract terrain heights]
  │  └─ ImageRenderer            [Convert to PNG]
  │
  └─ FileWatcher Thread          [Monitor world changes]
     └─ Updates LAST_UPDATE timestamp when files change

         ↓ HTTP/REST API

LAYER 3: WEB FRONTEND (HTML/CSS/JavaScript)
  │
  ├─ templates/index.html        [Main interface]
  │  ├─ Sidebar                  [Info, Chunks, Legend tabs]
  │  └─ Leaflet Map              [Interactive map viewer]
  │
  └─ Browser JavaScript          [Client-side logic]
     ├─ fetchStatus()            [Poll for updates]
     ├─ refreshMap()             [Reload map image]
     └─ pollForChanges()         [Check for new data every 5s]

         ↓ Displayed in Browser

LAYER 4: USER INTERFACE
  │
  └─ Web Browser (Any modern browser)
     ├─ Interactive map view
     ├─ Zoom & pan controls
     ├─ Real-time status updates
     └─ Chunk information display
"""

# ==============================================================================
# DATA FLOW: HOW UPDATES WORK
# ==============================================================================

"""
USER BUILDS IN MINECRAFT
    │
    └─→ Block placed in game
        └─→ Minecraft saves world files
            └─→ region/*.mca files updated (bytes written to disk)

FILE WATCHER DETECTS CHANGE
    │
    └─→ Watchdog monitors region/ directory
        └─→ File system event: file modified
            └─→ FileSystemEventHandler.on_modified() called
                └─→ LAST_UPDATE timestamp set to current time
                    └─→ Stored in global variable

BROWSER POLLS FOR UPDATES (Every 5 seconds)
    │
    └─→ JavaScript: setInterval(checkForUpdates, 5000)
        └─→ Fetch /api/status
            └─→ Server returns JSON with last_update timestamp
                └─→ Browser compares with previous timestamp
                    └─→ If changed → call refreshMap()

MAP REFRESH TRIGGERED
    │
    └─→ GET /api/map requested
        └─→ Server calls PARSER.generate_height_map_image()
            └─→ Reads region files from disk
            └─→ Parses binary data → extract heights
            └─→ Render pixels: height → color
            └─→ Create PIL Image with color data
            └─→ Convert to PNG bytes
                └─→ Send as image/png response

BROWSER DISPLAYS NEW MAP
    │
    └─→ JavaScript receives PNG image
        └─→ Remove old L.imageOverlay layer
            └─→ Add new imageOverlay with new image
                └─→ Map updates on screen
                    └─→ User sees changes! ✨
"""

# ==============================================================================
# REGION FILE FORMAT (.mca)
# ==============================================================================

"""
MINECRAFT ANVIL REGION FORMAT

File structure (little-endian where noted):
┌─────────────────────────────────────────────────────────────────┐
│ OFFSET    │ SIZE  │ CONTENT                                     │
├───────────┼───────┼─────────────────────────────────────────────┤
│ 0x0       │ 4KB   │ Chunk location table (1024 entries)         │
│           │       │   Each entry: 3 bytes offset + 1 byte count │
│           │       │   Offset in 4KB sectors                     │
│           │       │   Used to find chunk data                   │
├───────────┼───────┼─────────────────────────────────────────────┤
│ 0x1000    │ 4KB   │ Timestamp table (1024 entries, big-endian)  │
│           │       │   4 bytes per chunk = Unix timestamp        │
│           │       │   When chunk was last saved                 │
├───────────┼───────┼─────────────────────────────────────────────┤
│ 0x2000    │ ?     │ Chunk data (variable size)                  │
│           │       │   Chunks stored in sectors (4KB each)       │
│           │       │   Format:                                   │
│           │       │   • 4 bytes: data length (big-endian)       │
│           │       │   • 1 byte: compression type (2 = GZip)     │
│           │       │   • N bytes: compressed chunk data (NBT)    │
│           │       │   Padded to sector boundary with zeros      │
└─────────────────────────────────────────────────────────────────┘

REGION FILE NAMING: r.X.Z.mca
  X = region X coordinate (multiplied by 32 for chunk coords)
  Z = region Z coordinate
  
  Example: r.0.0.mca = region at (0,0)
           r.1.2.mca = region at (1,2)
           
  Each region file is 32×32 chunks = 512×512 blocks

CHUNK LAYOUT (inside region):
  1024 chunks per region (32×32 grid)
  Index = (chunk_x % 32) + (chunk_z % 32) * 32
  
  Chunk size: 16×16 blocks horizontally, 0-256 blocks tall (Y)
"""

# ==============================================================================
# NBT FORMAT (CHUNK DATA)
# ==============================================================================

"""
MINECRAFT NBT (Named Binary Tag) FORMAT

After GZip decompression, chunk data is in NBT format:
  • Binary, big-endian data format
  • Hierarchical tag structure
  • Compressed with GZip inside region files

CHUNK DATA STRUCTURE (Simplified):

Compound: Root
├─ Compound: Data
│  ├─ List: Sections              [Vertical slices]
│  │  └─ [Each section represents 16 blocks high]
│  ├─ Compound: Heightmaps
│  │  ├─ IntArray: MOTION_BLOCKING  [Surface height map]
│  │  └─ IntArray: WORLD_SURFACE    [Actual world surface]
│  ├─ List: BlockEntities         [Tile entities (chests, etc)]
│  ├─ List: Entities              [Mobs, items]
│  └─ Byte: LightPopulated        [Whether light was computed]

HEIGHTMAP EXTRACTION:
  The MOTION_BLOCKING heightmap contains 256 values:
  • One value per block column (16×16 = 256)
  • Values range from 0 to 384 (Y coordinate)
  • Represents highest solid block + 1 at each position
  
  This is what we use for rendering!
  
PARSING IMPLEMENTATION:
  1. Open .mca file → seek to chunk location
  2. Read 4-byte length + 1-byte compression type
  3. GZip decompress (type 2)
  4. Parse NBT compound tags
  5. Find Heightmaps → MOTION_BLOCKING → read 256 values
  6. Convert to image colors and render
"""

# ==============================================================================
# IMAGE RENDERING ALGORITHM
# ==============================================================================

"""
HOW HEIGHTS BECOME MAP COLORS

INPUT: Heightmap data from all loaded regions
  • 32 × 32 chunks = 1024 chunks
  • 256 height values per chunk = 262,144 total values
  • Range: 0 to 384 (Minecraft Y coordinate)

PROCESSING STEPS:

1. NORMALIZATION
   min_height = minimum(all heights)      # Lowest point in world
   max_height = maximum(all heights)      # Highest point
   range = max_height - min_height
   
   For each height:
     normalized = (height - min_height) / range  # 0.0 to 1.0

2. COLOR MAPPING (By height threshold)
   if height < 62:       color = (64, 164, 223)    # Water blue
   elif height < 80:     color = (34, 139, 34)     # Grass green
   elif height < 128:    color = (139, 69, 19)     # Stone brown
   else:                 color = (200, 200, 200)   # Snow white

3. GRADIENT ENHANCEMENT
   Blend with normalized value to show elevation:
   
   R = int(base_r × (0.5 + normalized × 0.5))
   G = int(base_g × (0.5 + normalized × 0.5))
   B = int(base_b × (0.5 + normalized × 0.5))
   
   Result: Higher elevation = brighter in that color

4. PIXEL MAPPING
   Image dimensions: 1024×1024 pixels (configurable)
   World dimensions: 96×96 chunks (32×32 from 9 regions × 3×3)
   
   chunk_idx → image coordinates:
     region_x = region_idx % 3
     region_z = region_idx // 3
     chunk_x = region_x * 32 + (chunk_idx % 32)
     chunk_z = region_z * 32 + (chunk_idx // 32)
     
     image_x = (chunk_x / 96) * image_width
     image_y = (chunk_z / 96) * image_height

5. PNG ENCODING
   Use PIL (Pillow) to create image
   Save to BytesIO buffer
   Return as Flask response with image/png mimetype

OUTPUT: PNG file (~50-200KB)
  Sent to browser for display on map
"""

# ==============================================================================
# FILE WATCHING IMPLEMENTATION
# ==============================================================================

"""
REAL-TIME CHANGE DETECTION

System: Watchdog (Python library)

ARCHITECTURE:
  Observer
  └─ FileSystemEventHandler (custom subclass)
     ├─ on_created()
     ├─ on_modified()    ← We use this!
     ├─ on_deleted()
     └─ on_moved()

IMPLEMENTATION:

class WorldChangeHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if event.src_path.endswith('.mca'):
            # File was modified
            global LAST_UPDATE
            with UPDATE_LOCK:
                LAST_UPDATE = datetime.now()
            print(f"World updated: {event.src_path}")

# Start watching
observer = Observer()
observer.schedule(
    WorldChangeHandler(),
    str(Path(WORLD_PATH) / "region"),
    recursive=False
)
observer.daemon = True
observer.start()

POLLING FLOW:
  Browser (every 5 sec)
    ├─ GET /api/status
    └─→ Server checks LAST_UPDATE timestamp
        └─→ If newer than browser's last_update:
            └─→ Browser calls refreshMap()
                └─→ GET /api/map
                    └─→ Server regenerates heightmap
                        └─→ Browser updates display

ADVANTAGES:
  ✓ Platform independent (Windows/Mac/Linux)
  ✓ Efficient (OS-level file notifications)
  ✓ Works across network shares
  ✓ Low CPU/memory overhead

LIMITATIONS:
  • ~5 second delay before browser updates (polling interval)
  • Some edge cases with network drive delays
"""

# ==============================================================================
# PERFORMANCE CHARACTERISTICS
# ==============================================================================

"""
BENCHMARK DATA (Approximate timings)

READING FILES:
  • Single region file (.mca):          ~100-150ms
  • 9 regions (3×3):                    ~1-1.5 seconds
  • Reading location table:             ~10ms
  • GZip decompression per chunk:       ~5-10ms

RENDERING:
  • 512×512 image:                      ~500ms
  • 1024×1024 image (default):          ~2 seconds
  • 2048×2048 image:                    ~8 seconds

NETWORK:
  • PNG file size (1024×1024):          ~50-150KB
  • Transfer time (typical):            ~100-300ms
  • API response time:                  ~2.5-3 seconds total

MEMORY USAGE:
  • Baseline:                           ~50MB
  • Loading 9 regions:                  ~100-150MB
  • Peak during rendering:              ~200-300MB

OPTIMIZATION TIPS:
  1. Reduce resolution (512×512) for faster updates
  2. Increase poll interval (10s) to reduce overhead
  3. Limit region count (currently hard-coded to 9)
  4. Add tile-based rendering for streaming
  5. Implement result caching

SCALABILITY CHALLENGES:
  • Current: ~96×96 chunks max (3×3 regions)
  • Problem: Memory/CPU grows with chunk count
  • Solution: Implement tile-based rendering
    - Render only visible tiles
    - Cache computed tiles
    - Stream on-demand
"""

# ==============================================================================
# BROWSER-SERVER COMMUNICATION
# ==============================================================================

"""
API COMMUNICATION FLOW

INITIALIZATION (Page load):
  Browser
    ├─ GET /api/status         ← Get initial state
    ├─ GET /api/chunks         ← List regions
    └─ GET /api/map            ← Initial map image

POLLING LOOP (Every 5 seconds):
  Browser
    └─ GET /api/status         ← Check if updated
        ├─ Response: timestamp unchanged
        │   └─→ No action needed
        └─ Response: timestamp changed
            └─→ GET /api/map   ← Fetch new image
                └─→ Update map on screen

MANUAL ACTIONS:
  User clicks "Refresh Map"
    └─ GET /api/map (with cache-bust ?t=timestamp)

USER CLICKS "Reset View"
    └─ JavaScript: map.fitBounds([...])
        └─ Leaflet resets view to full extent

REQUEST/RESPONSE EXAMPLES:

  GET /api/status
  
  Response:
  {
    "world_loaded": true,
    "world_path": "C:\\Users\\jack7\\..\\world",
    "last_update": "2026-07-31T21:15:30.123-04:00",
    "timestamp": "2026-07-31T21:15:40.456-04:00"
  }

  GET /api/map
  
  Response:
  Content-Type: image/png
  Content-Length: 85234
  [PNG binary data...]

  GET /api/chunks
  
  Response:
  {
    "total_chunks": 42,
    "chunks": [
      {
        "rx": 0,
        "rz": 0,
        "file": "r.0.0.mca"
      },
      ...
    ]
  }
"""

# ==============================================================================
# DEPLOYMENT CONSIDERATIONS
# ==============================================================================

"""
CURRENT STATE (Development):
  • Flask debug server (auto-reload)
  • Single-threaded rendering
  • In-memory state
  • No caching/persistence
  • Suitable for: Personal use, testing

PRODUCTION DEPLOYMENT:
  Recommended changes:

  1. Use production WSGI server
     - gunicorn: gunicorn -w 4 -b 0.0.0.0:5000 main:app
     - uWSGI: uwsgi --http :5000 --wsgi-file main.py --callable app
     - Waitress: waitress-serve --port=5000 main:app

  2. Add caching layer
     - Cache rendered images for 5-30 seconds
     - Reduce redundant rendering

  3. Implement result queuing
     - Queue rendering tasks
     - Return cached results while rendering

  4. Add logging/monitoring
     - Track API response times
     - Monitor file watch events
     - Alert on errors

  5. Scale rendering
     - Move to separate rendering process
     - Implement tile-based system
     - Add progress tracking

  6. Security hardening
     - Validate world path (no directory traversal)
     - Rate limiting on API
     - CORS configuration
     - Input sanitization

  7. Database
     - Store render history
     - Track world changes
     - Cache timestamps

  8. Docker deployment
     - Package with Python environment
     - Mount world directory as volume
     - Expose port 5000
"""

# ==============================================================================
# FUTURE ENHANCEMENTS
# ==============================================================================

"""
ROADMAP FOR IMPROVEMENTS:

SHORT TERM (Easy):
  ☐ Add biome colors to map
  ☐ Show player locations (if possible)
  ☐ Add export/screenshot button
  ☐ Improve color palette (user-configurable)
  ☐ Add night mode theme
  ☐ Keyboard shortcuts for zoom/pan

MEDIUM TERM (Medium difficulty):
  ☐ Tile-based rendering (faster updates)
  ☐ Show structure locations (mansions, temples)
  ☐ POI markers from player data
  ☐ Height overlay/contour lines
  ☐ 3D terrain visualization (Three.js)
  ☐ Time-lapse animation
  ☐ Comparison between saves

LONG TERM (Complex):
  ☐ Real-time multi-user tracking
  ☐ Database backend for history
  ☐ Mobile app
  ☐ Cloud sync/sharing
  ☐ Advanced analytics (builds, terrain changes)
  ☐ Integration with other Minecraft tools
"""

# ==============================================================================
# TESTING & DEBUGGING
# ==============================================================================

"""
TESTING THE SYSTEM:

1. Basic functionality test
   ✓ Start server: run_server.bat
   ✓ Visit: http://localhost:5000
   ✓ Check map displays
   ✓ Click Refresh button
   ✓ Check Info tab shows status

2. Update detection test
   ✓ Start server with real world
   ✓ Open map in browser
   ✓ Place blocks in Minecraft
   ✓ Wait 5-10 seconds
   ✓ Observe map update automatically

3. API testing
   # In PowerShell:
   Invoke-WebRequest http://localhost:5000/api/status | ConvertFrom-Json
   Invoke-WebRequest http://localhost:5000/api/chunks | ConvertFrom-Json

4. Debug logging
   Edit main.py, add:
   import logging
   logging.basicConfig(level=logging.DEBUG)
   
   Edit world_parser.py, add:
   print(f"DEBUG: Processing chunk {chunk_idx}")

COMMON ISSUES & SOLUTIONS:

Problem: Map shows blank
  Cause: No region files in world directory
  Fix: Copy region files from actual Minecraft world
       OR build something in-game and wait for files

Problem: Server crashes on startup
  Cause: Invalid world path or permissions
  Fix: Check path exists and contains region/ folder
       Run as administrator if needed

Problem: Map doesn't update
  Cause: File watcher not detecting changes
  Fix: Restart server
       Check world files are actually saved
       Verify region/ folder exists
       Check file permissions

Problem: Browser won't connect
  Cause: Firewall blocking port 5000
  Fix: Allow port in Windows Firewall
       OR use different port in main.py
       OR disable firewall (testing only!)
"""

print(__doc__)
