# Phase 0 stack (c): Godot overlay. Loads the VRM at runtime through godot-vrm's GLTFDocument
# extensions, walks her along the bottom of a fullscreen transparent window, supports drag/throw,
# and logs the same JSON lines as the web candidates so spike/bench.py and clicktest.py work.
#
# Env: SPIKE_FPS (cap, default 72), SPIKE_STILL, SPIKE_HEIGHT (logical px), SPIKE_MODEL, SPIKE_LOG,
#      SPIKE_SECONDS, SPIKE_CLICK = nofocus | region | none
#      nofocus: poll the cursor from Hyprland and toggle the window's no_focus prop (works on xdg windows)
#      region:  DisplayServer.window_set_mouse_passthrough (only honoured for layer surfaces)
extends Node3D

const VRMC_vrm = preload("res://addons/vrm/1.0/VRMC_vrm.gd")
const VRMC_springBone = preload("res://addons/vrm/1.0/VRMC_springBone.gd")
const VRMC_node_constraint = preload("res://addons/vrm/1.0/VRMC_node_constraint.gd")
const VRMC_materials_mtoon = preload("res://addons/vrm/1.0/VRMC_materials_mtoon.gd")
const VRMC_materials_hdr = preload("res://addons/vrm/1.0/VRMC_materials_hdr_emissiveMultiplier.gd")

var log_file: FileAccess
var t0 := Time.get_ticks_msec()
var cfg := {}
var ui_scale := 1.0            # physical px per logical px
var screen := Vector2(1280, 720)   # logical
var height_px := 300.0
var ppm := 1.0
var cw := 0.0
var ch := 0.0
var body := {"x": 260.0, "y": 720.0, "vx": 70.0, "vy": 0.0, "held": false, "facing": 1.0, "on_ground": true}
var drag_off := Vector2.ZERO
var trail: Array = []
var hovering := false
var avatar: Node3D
var skel: Skeleton3D
var bones := {}
var rest := {}
var phase := 0.0
var yaw := 0.0
var blink_t := 2.0
var cam: Camera3D
var intervals: Array = []
var proc_ms: Array = []
var stat_t := 0
var last_rect_key := ""
var last_frame_us := 0
var poll_thread: Thread
var cursor := Vector2(-1, -1)
var cursor_mutex := Mutex.new()
var no_focus = null
var quitting := false


func _log(type: String, data := {}) -> void:
	data["t"] = (Time.get_ticks_msec() - t0) / 1000.0
	data["type"] = type
	log_file.store_line(JSON.stringify(data))
	log_file.flush()


func _env(name: String, def: String) -> String:
	var v := OS.get_environment(name)
	return v if v != "" else def


func _ready() -> void:
	var log_path := _env("SPIKE_LOG", ProjectSettings.globalize_path("res://../results/godot-%d.jsonl" % Time.get_unix_time_from_system()))
	log_file = FileAccess.open(log_path, FileAccess.WRITE)
	cfg = {"fps": int(_env("SPIKE_FPS", "72")), "still": _env("SPIKE_STILL", "0") == "1",
		"click": _env("SPIKE_CLICK", "nofocus")}
	Engine.max_fps = cfg.fps
	height_px = float(_env("SPIKE_HEIGHT", "300"))
	var win := get_window()
	var vp_size := Vector2(get_viewport().get_visible_rect().size)
	ui_scale = DisplayServer.screen_get_scale()
	screen = vp_size   # Godot's viewport and input coordinates are already logical px on Wayland
	_log("start", {"host": "godot", "godot": Engine.get_version_info().string, "driver": RenderingServer.get_current_rendering_driver_name(),
		"method": RenderingServer.get_current_rendering_method(), "display": DisplayServer.get_name(),
		"viewport": [vp_size.x, vp_size.y], "scale": ui_scale, "window": [win.size.x, win.size.y], "click": cfg.click})
	_log("evt", {"kind": "webgl", "renderer": RenderingServer.get_video_adapter_name() + " / " + RenderingServer.get_video_adapter_vendor()})

	# Orthographic camera in metres mapped to the logical screen.
	ppm = height_px / 1.6
	cw = round(height_px * 0.75)
	ch = round(height_px * 1.12)
	cam = Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	cam.keep_aspect = Camera3D.KEEP_HEIGHT
	cam.size = screen.y / ppm
	cam.position = Vector3(screen.x / 2 / ppm, screen.y / 2 / ppm, 5)
	add_child(cam)
	var amb := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(1, 1, 1)
	env.ambient_light_energy = 0.6
	amb.environment = env
	add_child(amb)
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-0.6, 0.4, 0)
	add_child(sun)

	_load_avatar(_env("SPIKE_MODEL", ProjectSettings.globalize_path("res://models/sample.vrm")))
	body.y = screen.y
	if cfg.still:
		body.vx = 0.0
	if cfg.click == "nofocus":
		_set_no_focus(true)
		poll_thread = Thread.new()
		poll_thread.start(_poll_cursor)
	var secs := float(_env("SPIKE_SECONDS", "0"))
	if secs > 0:
		get_tree().create_timer(secs).timeout.connect(func(): _log("quit"); _quit())


func _load_avatar(path: String) -> void:
	var t := Time.get_ticks_msec()
	for ext in [VRMC_vrm.new(), VRMC_springBone.new(), VRMC_node_constraint.new(), VRMC_materials_mtoon.new(), VRMC_materials_hdr.new()]:
		GLTFDocument.register_gltf_document_extension(ext)
	var doc := GLTFDocument.new()
	var state := GLTFState.new()
	state.handle_binary_image = GLTFState.HANDLE_BINARY_EMBED_AS_UNCOMPRESSED
	var err := doc.append_from_file(path, state)
	if err != OK:
		_log("error", {"where": "vrm", "msg": "append_from_file failed: %d" % err})
		return
	avatar = doc.generate_scene(state)
	add_child(avatar)
	skel = avatar.find_children("*", "Skeleton3D", true, false)[0] if not avatar.find_children("*", "Skeleton3D", true, false).is_empty() else null
	var tris := 0
	for m in avatar.find_children("*", "MeshInstance3D", true, false):
		var mesh: Mesh = m.mesh
		for s in mesh.get_surface_count():
			var arr = mesh.surface_get_arrays(s)
			var idx = arr[Mesh.ARRAY_INDEX]
			tris += (idx.size() if idx else arr[Mesh.ARRAY_VERTEX].size()) / 3
	# Humanoid bone names: godot-vrm keeps a BoneMap on the top-level node's vrm_meta.
	var bone_map: BoneMap = null
	if "vrm_meta" in avatar and avatar.vrm_meta and "humanoid_bone_mapping" in avatar.vrm_meta:
		bone_map = avatar.vrm_meta.humanoid_bone_mapping
	if skel:
		for hb in ["Hips", "Spine", "Head", "LeftUpperArm", "RightUpperArm", "LeftUpperLeg", "RightUpperLeg", "LeftLowerLeg", "RightLowerLeg"]:
			var name: String = String(bone_map.get_skeleton_bone_name(hb)) if bone_map else hb
			var i := skel.find_bone(name)
			if i < 0:
				i = skel.find_bone(hb)   # godot-vrm usually renames bones to the humanoid profile
			if i >= 0:
				bones[hb] = i
				rest[hb] = skel.get_bone_rest(i)
	if skel and bones.is_empty():
		var names := []
		for i in skel.get_bone_count():
			names.append(skel.get_bone_name(i))
		_log("evt", {"kind": "bones", "names": names.slice(0, 60), "avatarScript": String(avatar.get_script().resource_path) if avatar.get_script() else ""})
	_log("evt", {"kind": "model", "name": path.get_file(), "loadMs": Time.get_ticks_msec() - t, "tris": tris,
		"bones": bones.keys(), "skeleton": skel != null, "springNodes": avatar.find_children("*", "Node", true, false).filter(func(n): return n.get_script() and String(n.get_script().resource_path).contains("secondary")).size()})


func _rect() -> Dictionary:
	return {"x": body.x - cw / 2, "y": body.y - ch + 6, "width": cw, "height": ch}


func _in_body(p: Vector2) -> bool:
	var r := _rect()
	return p.x >= r.x and p.x <= r.x + r.width and p.y >= r.y and p.y <= r.y + r.height


func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		var p: Vector2 = event.position / ui_scale   # Wayland input arrives in physical px
		_log("evt", {"kind": "mousemove", "x": round(p.x), "y": round(p.y), "inBody": _in_body(p)})
		hovering = _in_body(p)
		if body.held:
			body.x = p.x - drag_off.x
			body.y = p.y - drag_off.y
			trail.append([Time.get_ticks_msec(), body.x, body.y])
			if trail.size() > 6:
				trail.pop_front()
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		var p: Vector2 = event.position / ui_scale   # Wayland input arrives in physical px
		if event.pressed:
			_log("evt", {"kind": "mousedown", "x": round(p.x), "y": round(p.y), "inBody": _in_body(p), "button": 0})
			if _in_body(p):
				body.held = true
				body.vx = 0.0
				body.vy = 0.0
				drag_off = p - Vector2(body.x, body.y)
				trail.clear()
				_log("evt", {"kind": "dragstart"})
		elif body.held:
			body.held = false
			if trail.size() >= 2:
				var a = trail[0]
				var b = trail[-1]
				var dt := maxf((b[0] - a[0]) / 1000.0, 0.001)
				body.vx = (b[1] - a[1]) / dt
				body.vy = (b[2] - a[2]) / dt
			_log("evt", {"kind": "dragend", "vx": round(body.vx), "vy": round(body.vy)})


func _physics(dt: float) -> void:
	if body.held:
		body.on_ground = false
		return
	body.vy += 2200.0 * dt
	body.x += body.vx * dt
	body.y += body.vy * dt
	body.on_ground = body.y >= screen.y
	if body.on_ground:
		body.y = screen.y
		body.vy = -body.vy * 0.3 if absf(body.vy) > 250 else 0.0
		body.vx *= pow(0.02, dt)
		if not cfg.still and absf(body.vx) < 70:
			body.vx = body.facing * 70.0
	var half := cw / 2
	if body.x < half:
		body.x = half
		body.vx = absf(body.vx)
	if body.x > screen.x - half:
		body.x = screen.x - half
		body.vx = -absf(body.vx)
	if absf(body.vx) > 5:
		body.facing = signf(body.vx)


func _pose(dt: float, t: float) -> void:
	if not skel:
		return
	var walking: bool = body.on_ground and absf(body.vx) > 20 and not body.held
	phase += dt * (absf(body.vx) / 22.0 if walking else 0.0)
	var sw := sin(phase) if walking else 0.0
	var breathe := sin(t * 2.1) * 0.02
	yaw += ((body.facing * 0.9 if walking else 0.0) - yaw) * minf(1.0, dt * 6)
	avatar.rotation.y = yaw
	var held_arm := 0.9 if body.held else 0.0
	_rot("LeftUpperArm", Quaternion(Vector3.BACK, -1.2 + breathe - held_arm) * Quaternion(Vector3.RIGHT, -sw * 0.45))
	_rot("RightUpperArm", Quaternion(Vector3.BACK, 1.2 - breathe + held_arm) * Quaternion(Vector3.RIGHT, sw * 0.45))
	_rot("LeftUpperLeg", Quaternion(Vector3.RIGHT, sw * 0.5))
	_rot("RightUpperLeg", Quaternion(Vector3.RIGHT, -sw * 0.5))
	_rot("Spine", Quaternion(Vector3.RIGHT, breathe))
	_rot("Head", Quaternion(Vector3.UP, sin(t * 0.43) * 0.12))


func _rot(hb: String, q: Quaternion) -> void:
	if bones.has(hb):
		var r: Transform3D = rest[hb]
		skel.set_bone_pose_rotation(bones[hb], r.basis.get_rotation_quaternion() * q)


func _process(delta: float) -> void:
	var a := Time.get_ticks_usec()
	var now := a
	if last_frame_us > 0:
		intervals.append((now - last_frame_us) / 1000.0)
	last_frame_us = now
	var dt := minf(delta, 0.05)
	_physics(dt)
	_pose(dt, (Time.get_ticks_msec() - t0) / 1000.0)
	if avatar:
		avatar.position = Vector3(body.x / ppm, (screen.y - body.y) / ppm, 0)
	var r := _rect()
	var key := "%d,%d" % [round(r.x), round(r.y)]
	if key != last_rect_key:
		last_rect_key = key
		_log("rect", r)
		if cfg.click == "region":
			var s := 1.0
			DisplayServer.window_set_mouse_passthrough(PackedVector2Array([
				Vector2(r.x, r.y) * s, Vector2(r.x + r.width, r.y) * s,
				Vector2(r.x + r.width, r.y + r.height) * s, Vector2(r.x, r.y + r.height) * s]))
	if cfg.click == "nofocus":
		cursor_mutex.lock()
		var c := cursor
		cursor_mutex.unlock()
		if c.x >= 0:
			_set_no_focus(not (_in_body(c) or body.held))
	proc_ms.append((Time.get_ticks_usec() - a) / 1000.0)
	if Time.get_ticks_msec() - stat_t >= 1000:
		_send_stats()


func _send_stats() -> void:
	var s := intervals.duplicate()
	s.sort()
	var q := func(p: float) -> float: return snappedf(s[mini(s.size() - 1, int(p * s.size()))], 0.01) if s.size() else 0.0
	var expected: float = 1000.0 / cfg.fps if cfg.fps > 0 else q.call(0.5)
	var late := s.filter(func(x): return x > expected * 1.5).size()
	var p := proc_ms.duplicate()
	p.sort()
	_log("stats", {"fps": s.size(), "rafHz": s.size(), "p50": q.call(0.5), "p95": q.call(0.95), "p99": q.call(0.99), "max": q.call(1.0),
		"late": late, "cap": cfg.fps, "jsMsP50": snappedf(p[p.size() / 2], 0.01) if p.size() else 0.0})
	intervals.clear()
	proc_ms.clear()
	stat_t = Time.get_ticks_msec()


# --- Hyprland: cursor polling + no_focus toggle (xdg windows ignore input regions on Hyprland) ---
func _poll_cursor() -> void:
	while not quitting:
		var out := []
		if OS.execute("hyprctl", ["-j", "cursorpos"], out) == 0 and out.size() > 0:
			var j = JSON.parse_string(out[0])
			if j is Dictionary:
				cursor_mutex.lock()
				cursor = Vector2(j.x, j.y)
				cursor_mutex.unlock()
		OS.delay_msec(16)


func _set_no_focus(v: bool) -> void:
	if no_focus == v:
		return
	no_focus = v
	OS.create_process("hyprctl", ["dispatch", 'hl.dsp.window.set_prop({ prop = "no_focus", value = "%d", window = "class:^(alice-spike)$" })' % (1 if v else 0)])


func _quit() -> void:
	quitting = true
	if poll_thread:
		poll_thread.wait_to_finish()
	get_tree().quit()


func _exit_tree() -> void:
	quitting = true
	if poll_thread and poll_thread.is_started():
		poll_thread.wait_to_finish()
