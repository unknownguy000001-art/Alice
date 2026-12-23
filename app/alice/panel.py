"""What is on the settings panel: its tabs, and for every option in settings.toml a label, a short explanation and the
kind of control. The page draws it (web/js/panel.js); the file ~/.config/alice/settings.toml stays the source of truth.

An option that is not described here still shows up: on its section's tab (HOME), with a control that fits its type and
the comment from app/defaults/settings.toml. So a new setting needs nothing but its line in that file; describing it
here makes it nicer. tools/paneltest.py checks that every option is on exactly one tab (the short page repeats a few; TWICE)."""
from . import settings as cfg
from . import sound
from .tray import CLIP_MENUS

FPS = [12, 16, 18, 24, 36, 48, 72, 144]            # her real rates: the display's 144 divided by a whole number
LOW_FPS = [1, 2, 3, 4, 6, 8, 12]
HOUR = {'min': 0, 'max': 24, 'step': 1, 'unit': ':00'}

# One choice for all frame rates. 'smooth' is what settings.toml starts with.
PRESETS = [
    ('saver', 'Saver', {'fps_drag': 72, 'fps_active': 36, 'fps_walk': 24, 'fps_gesture': 18, 'cursor_fps': 24, 'plugged_life_fps': 24, 'plugged_life_fps_min': 12}),
    ('balanced', 'Balanced', {'fps_drag': 144, 'fps_active': 72, 'fps_walk': 36, 'fps_gesture': 24, 'cursor_fps': 36, 'plugged_life_fps': 36, 'plugged_life_fps_min': 12}),
    ('smooth', 'Smooth', {'fps_drag': 144, 'fps_active': 72, 'fps_walk': 36, 'fps_gesture': 24, 'cursor_fps': 72, 'plugged_life_fps': 48, 'plugged_life_fps_min': 16}),
    ('max', 'Maximum', {'fps_drag': 144, 'fps_active': 144, 'fps_walk': 72, 'fps_gesture': 72, 'cursor_fps': 144, 'plugged_life_fps': 72, 'plugged_life_fps_min': 36}),
]


def preset_keys(values):
    return {f"{'render' if k.startswith('fps_') else 'life'}.{k}": v for k, v in values.items()}


def _clip(note, do, state=None, none=None):
    """none: what an empty choice is called (else: the automatic mix)"""
    return {'kind': 'clip', 'note': note, 'show': do, **({'state': state} if state else {}), **({'none': none} if none else {})}


NO_CLIP = 'Today (no clip)'          # as she did it before there were clips for it


# (option, label, explanation, more)   more: min max step unit | steps | choices | names {value: word} | kind ...
LIVE = ('life.liveliness', 'Liveliness', 'How alive she is while nothing happens. 0: she stands still and costs almost nothing. 1: normal. 2: restless.',
        {'min': 0, 'max': 2, 'step': 0.05, 'names': {0: 'still'}, 'ends': ['still', 'lively']})
POWER = ('life.power_mode', 'Power', 'Auto: everything on mains power, cheaper on battery.', {'choices': [('auto', 'Auto'), ('full', 'Always full'), ('saver', 'Always saver')]})
SIZE = ('avatar.height', 'Size', 'Her height on the screen. The mouse wheel over her does the same.', {'min': 80, 'max': 600, 'step': 1, 'unit': 'px'})
ACTIVITY = ('behavior.activity', 'Activity', 'How often she gets up to something by herself.', {'min': 0.2, 'max': 2, 'step': 0.05, 'unit': '×', 'ends': ['calm', 'restless']})
WANDER = ('behavior.wander', 'Does things by herself', 'Off: she stays where she is until you move her or ask for something.', {})
CURSOR = ('life.look_at_cursor', 'Watches the cursor', 'Her eyes, head and upper body follow it.', {})
MUSIC = ('dance.to_music', 'Dances to music', 'While a music app plays.', {})
STRENGTH = ('awareness.strength', 'How often she reacts', 'To what she notices. Focus: once in 10 minutes at most, without speech bubbles. Cozy: 6 to 10 times an hour. Playful: up to 20.',
            {'choices': [('focus', 'Focus'), ('cozy', 'Cozy'), ('playful', 'Playful')]})
TALK = ('interact.random_messages', 'Speech bubbles', 'A line now and then while she is dragged, sits or dances.', {})
MUTE = ('sound.muted', 'Muted', 'None of her sounds (also Tray > Mute her). She notices, as when you mute her in the mixer.', {})
PRESET = {'kind': 'preset', 'label': 'Frame rate', 'note': 'Sets all the frame rates at once.',
          'presets': [{'id': i, 'label': label, 'values': preset_keys(v)} for i, label, v in PRESETS]}


AUTOSTART = {'kind': 'state', 'state': 'autostart', 'do': 'autostart', 'label': 'Starts with the desktop', 'note': 'An autostart entry in ~/.config/autostart.'}


# The Sound tab's per-action rows (sound_choices.toml; the widget asks the host for the rest): [(kind, label)] per group.
SOUND_ACTIONS = (
    [('picked_up', 'You pick her up'), ('head_pat', 'A head pat'), ('poke', 'A poke'), ('landing', 'She lands'),
     ('landing_hard', 'A hard landing, or a wall')],
    [('muted', 'You turn her down or mute her'), ('unmuted', 'She can be heard again'), ('welcome_back', 'You are back'),
     ('charger', 'The charger goes in'), ('chime', 'Other reactions')],
    [('timer', 'A timer ends'), ('alarm', 'An alarm'), ('break', 'Time for a break')],
)


def buttons(*names):
    return {'kind': 'buttons', 'names': list(names)}


def characters():
    """her personalities, by name ('': the first, character.py)"""
    from .mind import character
    return [('' if n == 0 else w.key, w.name if w.key == character.slug(w.name) else f'{w.name} ({w.key})') for n, w in enumerate(character.all_of_them().values())]


def voices():
    from .parts import voice
    return voice.voices()


VOICE = [('voice.on', 'Her voice', 'She speaks Japanese, with English subtitles.', {}),
         ('voice.volume', 'How loud', '', {'min': 0, 'max': 1, 'step': 0.05})]
WHICH = ('voice.name', 'Which voice', 'Hear all six: open ~/.local/share/alice/voices/index.html', {'choices': voices()})
STOP = ('control.stop_key', 'Stop key', 'Ends all she does, at once.', {'kind': 'text', 'placeholder': 'SUPER + ESCAPE'})
PRANKS = ('control.pranks', 'Pranks', 'Now and then. Everything is put back.', {})
CORNER = ('corner.show', 'Her corner', 'Bed, desk, lamp and shelf.', {'choices': [('auto', 'When she needs it'), ('always', 'Always'), ('never', 'Never')]})

# The one short page the panel opens with; everything else is behind its "Advanced" button (panel.js). Each row stands on its own tab too.
SHORT = [
    *VOICE,
    ('awareness.strength', 'How often she wants you', 'Always quiet in fullscreen, in calls and in focus time.', {'choices': [('focus', 'Rarely'), ('cozy', 'Normal'), ('playful', 'Often')]}),
    SIZE, PRANKS, STOP, CORNER, AUTOSTART,
]

TABS = [
    ('quick', 'Settings', '', [(None, SHORT), (None, [buttons('pause', 'hide', 'quit')])]),
    ('models', 'Models', 'Click one and she changes into it. Put your own .vrm files into the models folder.', [
        (None, [{'kind': 'models'}, buttons('open-models', 'rescan')]),
        (None, [('avatar.random_model', 'A random one each time', 'She starts as one of these, picked by chance.', {})]),
    ]),
    ('looks', 'Looks', 'How she looks, the light on her, and the colours of this menu.', [
        ('Her', [SIZE,
                 ('avatar.chibi', 'Chibi', 'A small body with a big head.', {}),
                 ('avatar.style', 'Moves like', 'Masculine: Mate Engine’s husbando clips for standing, sitting, dancing and being dragged.', {'choices': [('feminine', 'Feminine'), ('masculine', 'Masculine')]}),
                 ('avatar.particles', 'Sparkles', 'When she dances, is patted or turns chibi.', {}),
                 ('avatar.sit_legs', 'Posed legs on edges', 'Knees together, small kicks, crossed ankles. Off: the legs of the clips.', {})]),
        ('Light', [('look.light', 'Brightness', '', {'min': 0.3, 'max': 2, 'step': 0.05, 'unit': '×'}),
                   ('look.ambient', 'Soft light', 'The light from all sides: more of it, fewer shadows.', {'min': 0, 'max': 2, 'step': 0.05, 'unit': '×'}),
                   ('look.light_color', 'Colour', '', {'kind': 'color', 'swatches': ['#ffffff', '#ffe8d0', '#ffcf9e', '#ffd6e8', '#d9ccff', '#c8e2ff']}),
                   ('look.day_night', 'Follows the time of day', 'Daylight, a warm evening, a dim blue night.', {})]),
        ('When she starts', [('avatar.start_x', 'Place', 'From the left to the right side of the screen.', {'min': 0, 'max': 1, 'step': 0.01, 'scale': 100, 'unit': '%'}),
                             ('avatar.intro', 'Entrance', 'A little arrival scene when she starts or changes her model.', {})]),
        ('This menu', [('panel.theme', 'Theme', '', {'choices': [('dark', 'Dark'), ('light', 'Light')]}),
                       ('panel.hue', 'Colour', '', {'kind': 'hue', 'min': 0, 'max': 360, 'step': 1, 'unit': '°'}),
                       ('panel.saturation', 'Strength of the colour', '', {'min': 0, 'max': 1.5, 'step': 0.05, 'unit': '×'})]),
    ]),
    ('life', 'Life', 'What keeps her moving while she does nothing in particular.', [
        (None, [LIVE]),
        ('Watching you', [CURSOR,
                          ('life.head_blend', 'Head', 'How much it follows the cursor.', {'min': 0, 'max': 1.4, 'step': 0.05}),
                          ('life.spine_blend', 'Upper body', '', {'min': 0, 'max': 1, 'step': 0.05}),
                          ('life.eye_blend', 'Eyes', '', {'min': 0, 'max': 1, 'step': 0.05}),
                          ('life.glances', 'Looks around', 'When the cursor is still: around her, and at you.', {})]),
        ('Standing around', [('life.idle_switch_time', 'Another pose every', 'Divided by liveliness.', {'min': 3, 'max': 60, 'step': 1, 'unit': 's'}),
                             ('life.idle_transition_time', 'Blend between poses', '', {'min': 0.2, 'max': 5, 'step': 0.1, 'unit': 's'})]),
        ('Hair and clothes', [('life.hair_weight', 'Hair weight', 'Hair, ears and tail. Kept for each model. 0: as the model was made.', {'min': 0, 'max': 2, 'step': 0.05, 'unit': '×', 'ends': ['light', 'heavy']}),
                              ('life.clothes_weight', 'Clothes weight', 'Skirt, sleeves, ribbons and accessories. Kept for each model.', {'min': 0, 'max': 2, 'step': 0.05, 'unit': '×', 'ends': ['light', 'heavy']}),
                              ('life.breeze', 'Breeze', 'A light, uneven wind while she stands. Kept for each model.', {'min': 0, 'max': 2, 'step': 0.05, 'unit': '×', 'names': {0: 'none'}}),
                              ('life.hair_motion', 'They follow her', 'How much of her movement they feel.', {'min': 0, 'max': 1, 'step': 0.05})]),
    ]),
    ('behaviour', 'Behaviour', 'What she does by herself, and when she sleeps.', [
        ('By herself', [WANDER, ACTIVITY,
                        ('behavior.idle_min', 'Pause between two things', 'At least.', {'min': 1, 'max': 120, 'step': 1, 'unit': 's'}),
                        ('behavior.idle_max', '… at most', '', {'min': 2, 'max': 300, 'step': 1, 'unit': 's'}),
                        ('behavior.bored_seconds', 'Bored after', 'The more bored she is, the more she gets up to.', {'min': 20, 'max': 900, 'step': 10, 'unit': 's'})]),
        ('Her mind', [('mind.provider', 'Who answers', 'When you talk to her. By itself: Cloudflare as soon as your keys are there. Cloudflare: free, needs your two keys; what you type goes to Cloudflare. What is left today stands in the chat box.',
                       {'choices': [('auto', 'By itself'), ('cloudflare', 'Cloudflare'), ('fake', 'Pretend'), ('off', 'Nobody')]}),
                       ('mind.personality', 'Who she is', 'Your files in ~/.config/alice/: personality.md and personality-NAME.md. Each has its own memory and mood. Switches at once.', {'choices': characters}),
                       ('mind.own_life', 'Her own life', 'Her mind plans what she does next, every few minutes and when something happens. None while you are away.',
                        {'min': 0, 'max': 1, 'step': 0.1, 'ends': ['calm', 'lively'], 'names': {0: 'off'}}),
                       ('mind.talk_first', 'Starts talking', 'When you come back, when she has a thought or wants something, and about what is on your screen. So often an hour at most. Never in fullscreen, quiet hours, private apps or a focus session.',
                        {'min': 0, 'max': 12, 'step': 1, 'unit': '× / hour', 'names': {0: 'never'}})]),
        ('What she may do', [PRANKS, CORNER, ('corner.side', 'Where her corner is', '', {'choices': [('right', 'Right'), ('left', 'Left')]}), ('behavior.jump', 'Jump between windows', '', {}),
                             ('behavior.climb', 'Climb windows', '', {}),
                             ('behavior.hang', 'Hang from edges', '', {}),
                             ('behavior.fly', 'Fly', '', {}),
                             ('behavior.sleep', 'Sleep', 'Naps when she is tired, and at night.', {})]),
        ('What she did on the computer', [STOP,
                                          {'kind': 'did'}]),
        ('Speeds', [('behavior.walk_speed', 'Walking', 'Auto: the speed of the clip, so that her feet don’t slide.', {'min': 0, 'max': 200, 'step': 5, 'unit': 'px/s', 'names': {0: 'auto'}}),
                    ('behavior.climb_speed', 'Climbing', 'Auto: the speed of the clip, so that her hands don’t slip.', {'min': 0, 'max': 200, 'step': 5, 'unit': 'px/s', 'names': {0: 'auto'}}),
                    ('behavior.fly_speed', 'Flying', '', {'min': 40, 'max': 500, 'step': 10, 'unit': 'px/s'}),
                    ('behavior.jump_height', 'Highest jump', 'In her own heights.', {'min': 0.3, 'max': 3, 'step': 0.1, 'unit': '×'})]),
        ('Sleep', [('behavior.night_start', 'Goes to bed at', 'The same hour twice: no night.', HOUR),
                   ('behavior.night_end', 'Gets up at', '', HOUR),
                   ('behavior.sleep_pose', 'On the floor', '', {'choices': [('any', 'Either'), ('lie', 'Lies down'), ('curl', 'Curls up')]}),
                   ('behavior.sleep_after_idle', 'Falls asleep when left alone for', 'Wherever she is. Off: only when she is tired.', {'min': 0, 'max': 1800, 'step': 10, 'unit': 's', 'names': {0: 'off'}}),
                   ('behavior.awake_minutes', 'Tired after', '', {'min': 10, 'max': 480, 'step': 5, 'unit': 'min'}),
                   ('behavior.sleep_minutes', 'Rested after', '', {'min': 1, 'max': 120, 'step': 1, 'unit': 'min'}),
                   ('behavior.nap_min', 'A nap lasts', 'At least.', {'min': 1, 'max': 60, 'step': 1, 'unit': 'min'}),
                   ('behavior.nap_max', '… at most', '', {'min': 1, 'max': 120, 'step': 1, 'unit': 'min'})]),
    ]),
    ('moves', 'Moves', 'Which clip she uses for what. Pick one and she shows it to you.', [
        ('Standing and walking', [('clips.idle', 'Standing', '', _clip('', 'stand')),
                                  ('clips.walk', 'Walking', '', _clip('', 'stroll')),
                                  ('clips.start_walk', 'Start walking', 'A very short walk just starts slowly.', _clip('', 'stroll', none=NO_CLIP)),
                                  ('clips.stop_walk', 'Stop walking', '', _clip('', 'stroll', none=NO_CLIP)),
                                  ('clips.turn', 'Turning', 'To the side, before she walks off.', _clip('', 'stroll', 'turn_left', NO_CLIP)),
                                  ('clips.gesture', 'Fidgets', '', _clip('', 'gesture')),
                                  ('clips.emote', 'Something cute', '', _clip('', 'emote')),
                                  ('clips.dance', 'Dancing', '', _clip('', 'dance'))]),
        ('Sitting and leaning', [('clips.sit', 'On an edge', '', _clip('', 'dangle')),
                                 ('clips.sit_floor', 'On the floor', '', _clip('', 'sitfloor')),
                                 ('clips.lean', 'Leaning on a window', '', _clip('', 'lean'))]),
        ('You and her', [('clips.poke', 'When you poke her', '', _clip('', 'react')),
                         ('clips.held', 'When you drag her', 'Drag her to see it.', _clip('', ''))]),
        ('Climbing and flying', [('clips.hang', 'Hanging', '', _clip('', 'hang')),
                                 ('avatar.fly_clip', 'Flying', '', _clip('', 'fly', 'fly')),
                                 ('avatar.climb_clip', 'Climbing', '', _clip('', 'climb', 'climb')),
                                 ('avatar.climb_route', 'Way up a window', '', {'choices': [('', 'Either'), ('side', 'Its side'), ('front', 'Its front')], 'show': 'climb'}),
                                 ('avatar.pull_up', 'Onto the top', 'Braced: feet on the window. Free: only with her arms.', {'choices': [('', 'Auto'), ('braced', 'Braced'), ('free', 'Free')], 'show': 'climb'}),
                                 ('avatar.climb_down', 'Way down', '', {'choices': [('', 'Mix'), ('clip', 'Climb'), ('slide', 'Slide'), ('drop', 'Let go')], 'show': 'climbdown'})]),
    ]),
    ('touch', 'Touch', 'How she reacts to your mouse, and what she says.', [
        ('Your hand', [('interact.follow_mouse', 'Follows your mouse', 'Eyes, head, and her whole body when the cursor stays to one side.', {'min': 0, 'max': 1, 'step': 0.05, 'ends': ['calm', 'very curious']}),
                       ('interact.head_pat', 'Head pats', 'Rub the cursor over her head, without a click.', {}),
                       ('interact.hand_holding', 'Holds your hand', 'Bring the cursor to one of her hands, then lead her.', {}),
                       ('interact.hand_notice_px', 'Notices your hand from', '', {'min': 10, 'max': 200, 'step': 5, 'unit': 'px'}),
                       ('interact.shy_hover', 'Shy', 'When the cursor rests on her middle.', {}),
                       ('interact.scroll_resize', 'Mouse wheel changes her size', '', {})]),
        ('Dragging her', [('interact.window_sit_drag', 'Sits down on windows', 'Hold her hips on a window’s top edge for a moment.', {}),
                          ('interact.edge_hide_drag', 'Hides at the screen sides', 'And peeks out.', {})]),
        ('Talking', [TALK, ('interact.message_language', 'Language', '', {'choices': [('en', 'English'), ('ja', '日本語')]})]),
    ]),
    ('awareness', 'Awareness', 'What she notices while you use the computer. She keeps it in mind while she runs: nothing is written down, and nothing leaves this computer.', [
        ('What she notices now', [{'kind': 'aware'}]),
        ('She notices', [('awareness.apps', 'Apps and windows', 'Which app you are in and for how long, what opens and closes, the workspace.', {}),
                         ('awareness.idle', 'Whether you are there', 'From the keyboard and the mouse, not what you type.', {}),
                         ('awareness.away_minutes', 'You are away after', '', {'min': 1, 'max': 60, 'step': 1, 'unit': 'min'}),
                         ('awareness.power', 'Charger and battery', '', {}),
                         ('awareness.battery_low', 'The battery is low from', '', {'min': 5, 'max': 50, 'step': 1, 'unit': '%'}),
                         ('awareness.heat', 'How warm the processor is', '', {}),
                         ('awareness.hot_degrees', 'It is hot from', '', {'min': 60, 'max': 100, 'step': 1, 'unit': '°C'}),
                         ('awareness.clock', 'The time of day', '', {}),
                         ('awareness.media', 'Music and videos', 'A player plays, pauses or plays another song. The title stays in her memory only.', {}),
                         ('awareness.notifications', 'Notifications', 'From which app, and how urgent: never what they say. Not while Noctalia’s Do Not Disturb is on.', {}),
                         ('awareness.long_minutes', 'A long time in one app', 'Then she offers you a break.', {'min': 10, 'max': 180, 'step': 5, 'unit': 'min'})]),
        ('She shows it', [('awareness.react', 'Reacts to it', 'Off: she only notices. What she does: her reactions file.', {}), STRENGTH,
                          ('awareness.quiet_hours', 'Quiet at night', 'In these hours she reacts only to what is on your screen, softly and rarely. A nearly empty battery still counts.', {}),
                          ('behavior.night_start', 'From', 'The same hours as her bedtime (Behaviour).', HOUR),
                          ('behavior.night_end', 'To', '', HOUR),
                          buttons('open-reactions')]),
        ('Private apps', [('awareness.private_apps', '', 'She only knows “a private app” is open: not its name, not its title. Names, or patterns such as bitwarden.*', {'kind': 'list', 'suggest': 'windows', 'hint': 'open now'})]),
        ('Private pages', [('awareness.private_titles', '', 'The same for every window with one of these in its title, such as your bank’s page in the browser.', {'kind': 'list'})]),
    ]),
    ('music', 'Music', 'She knows when one of these apps plays. With “She listens” on she also hears how loud it is and its beat, from that app’s own sound only (never other apps, never the microphone), while it plays. Nothing is recorded or kept.', [
        ('Dancing', [MUSIC,
                     ('dance.listen', 'She listens', 'A clear beat: she dances. Calm music: she sways. A podcast or a voice: neither. Off: she dances whenever one of these apps plays.', {}),
                     ('dance.switch', 'Changes the dance', '', {}),
                     ('dance.switch_seconds', 'Another dance every', '', {'min': 5, 'max': 120, 'step': 1, 'unit': 's'}),
                     ('dance.transition_seconds', 'Blend between dances', '', {'min': 0.2, 'max': 8, 'step': 0.1, 'unit': 's'})]),
        ('Apps she dances to', [('dance.apps', '', 'Names, or patterns such as firefox.*', {'kind': 'list', 'suggest': 'audio', 'hint': 'playing now'})]),
    ]),
    ('sound', 'Sound', 'Her own sounds: a stream called “Alice” in your mixer, where you can turn her down or mute her (she notices). None in Focus or in quiet hours.', [
        ('Her voice', [*VOICE, WHICH]),
        ('Her sounds', [('sound.on', 'Sounds', 'Off: she makes none (alarms and timers still ring, see below).', {}), MUTE,
                        ('sound.pack', 'Sound pack', 'Default: Kenney’s chimes. Others: your private packs in ~/.config/alice/sounds/ (voices and chimes; tools/make_sound_pack.py). Switches at once. Amitaro pack — Voice: Amitaro’s Voice Material Studio (https://amitaro.net/).', {'choices': sound.packs}),
                        ('sound.volume', 'Volume', 'Of all her sounds, under the mixer’s own volume for her.', {'min': 0, 'max': 1, 'step': 0.05, 'scale': 100, 'unit': '%'}),
                        ('sound.pitch_vary', 'A little different each time', 'Higher or lower, up to this much.', {'min': 0, 'max': 0.2, 'step': 0.01, 'scale': 100, 'unit': '%'})]),
        ('Touch & motion', [{'kind': 'sound_actions', 'actions': SOUND_ACTIONS[0]}]),
        ('Reactions', [{'kind': 'sound_actions', 'actions': SOUND_ACTIONS[1]}]),
        ('Timers & alarms', [{'kind': 'sound_actions', 'actions': SOUND_ACTIONS[2]}]),
        ('In the mixer', [('sound.keep_open', 'Her stream stays open', 'An open stream keeps the sound chip awake. Closed, she is not in the mixer until her next sound: use the mute switch here or in the tray.',
                           {'choices': [('mains', 'On mains power'), ('always', 'Always'), ('short', '30 s after a sound')]})]),
    ]),
    ('timers', 'Timers', 'A timer, an alarm or a focus session (also Tray > Timers, or right-click her). They survive a restart. While one rings, one click on her stops it.', [
        (None, [{'kind': 'timers'}]),
        ('Focus sessions', [('timers.focus_minutes', 'Work', 'While you work she sits quietly on your window and reacts as in Focus.', {'min': 1, 'max': 120, 'step': 1, 'unit': 'min'}),
                            ('timers.break_minutes', 'Break', 'She stretches and calls you.', {'min': 1, 'max': 60, 'step': 1, 'unit': 'min'}),
                            ('timers.focus_rounds', 'Rounds', '', {'min': 1, 'max': 12, 'step': 1})]),
        ('Ringing', [('timers.sound', 'They ring', 'Also in Focus, in quiet hours and when she is muted. Off: she only calls you.', {}),
                     ('timers.volume', 'How loud', '', {'min': 0, 'max': 1, 'step': 0.05, 'scale': 100, 'unit': '%'}),
                     ('timers.ring_seconds', 'Rings for', 'When nobody comes.', {'min': 10, 'max': 600, 'step': 5, 'unit': 's'}),
                     ('timers.timer_minutes', 'A timer without a length', 'D-Bus “timer” on its own.', {'min': 1, 'max': 240, 'step': 1, 'unit': 'min'})]),
    ]),
    ('rates', 'Frame rates', 'More frames look smoother and cost more CPU. Her real rate is always the display’s divided by a whole number.', [
        (None, [PRESET, POWER, {'kind': 'live'}]),
        ('Moving', [('render.fps_drag', 'Dragged', 'The spot you hold stays under the cursor.', {'steps': FPS, 'unit': 'fps'}),
                    ('render.fps_active', 'Falling, jumping, reacting', '', {'steps': FPS, 'unit': 'fps'}),
                    ('render.fps_walk', 'Walking, climbing, flying', '', {'steps': FPS, 'unit': 'fps'}),
                    ('render.fps_gesture', 'Gestures, hanging', '', {'steps': FPS, 'unit': 'fps'}),
                    ('life.cursor_fps', 'Cursor moving near her', 'The most expensive one.', {'steps': FPS, 'unit': 'fps'}),
                    ('render.fps_big', 'Big screen', '', {'steps': FPS, 'unit': 'fps'}),
                    ('render.fps_screencast', 'At most, while the screen is recorded', '', {'steps': FPS, 'unit': 'fps'}),
                    ('render.settle', 'Hair settles for', 'After a movement.', {'min': 0, 'max': 4, 'step': 0.1, 'unit': 's'})]),
        ('Standing, on mains power', [('life.plugged_life_fps', 'At most', 'The rate follows how fast she moves.', {'steps': FPS[:-1], 'unit': 'fps'}),
                                      ('life.plugged_life_fps_min', 'At least', '', {'steps': LOW_FPS[2:] + FPS[1:6], 'unit': 'fps'}),
                                      ('life.plugged_smooth_px', 'Largest step per frame', 'Smaller: smoother.', {'min': 0.5, 'max': 8, 'step': 0.1, 'unit': 'px'})]),
        ('Standing, on battery or saver', [('life.life_fps', 'At most', '', {'steps': FPS[:-1], 'unit': 'fps'}),
                                           ('life.life_fps_min', 'At least', '', {'steps': LOW_FPS[2:] + FPS[1:6], 'unit': 'fps'}),
                                           ('life.smooth_px', 'Largest step per frame', '', {'min': 0.5, 'max': 8, 'step': 0.1, 'unit': 'px'}),
                                           ('life.battery_liveliness', 'Liveliness', 'Multiplied by this.', {'min': 0, 'max': 1, 'step': 0.05, 'unit': '×'}),
                                           ('life.battery_fps_scale', 'Rates near the cursor', 'Multiplied by this.', {'min': 0.1, 'max': 1, 'step': 0.05, 'unit': '×'})]),
        ('Standing still (liveliness 0), asleep', [('render.fps_idle', 'Right after something happened', '', {'steps': LOW_FPS + FPS[1:5], 'unit': 'fps'}),
                                                   ('render.rest_after', '… for', '', {'min': 0, 'max': 30, 'step': 1, 'unit': 's'}),
                                                   ('render.fps_rest', 'Then', '', {'steps': LOW_FPS, 'unit': 'fps'}),
                                                   ('render.fps_sleep', 'Asleep', '', {'steps': LOW_FPS, 'unit': 'fps'})]),
        ('Picture', [('render.pixel_ratio', 'Sharpness', 'Pixels drawn for each point of the screen. Auto is sharpest.', {'choices': [(0, 'Auto'), (2, '2'), (1.5, '1.5'), (1, '1')]}),
                     ('render.antialias', 'Smooth outlines', '', {'restart': True})]),
        ('Reading the cursor', [('life.cursor_hz', 'While it is still', '', {'min': 1, 'max': 30, 'step': 1, 'unit': '/s'}),
                                ('life.cursor_hz_active', 'While it moves', '', {'min': 10, 'max': 144, 'step': 1, 'unit': '/s'})]),
    ]),
    ('screen', 'Screen', 'Filling the screen, and getting out of the way.', [
        ('Screen saver', [('bigscreen.screensaver', 'Screen saver', 'She fills the screen when you are away. Any input ends it.', {}),
                          ('bigscreen.screensaver_minutes', 'After', '', {'min': 1, 'max': 180, 'step': 1, 'unit': 'min'}),
                          buttons('bigscreen')]),
        ('She hides for', [('hide.videos', 'Fullscreen videos', 'Players, and browsers on one of the pages below.', {}),
                           ('hide.games', 'Fullscreen games', '', {}),
                           ('hide.any_media', 'Anything that plays in fullscreen', 'Music too.', {}),
                           ('hide.hotkey', 'Hotkey: hide or show her', 'Empty: none. Works over a fullscreen video too.', {'kind': 'text', 'placeholder': 'SUPER + ALT + A'})]),
        ('Always hides for', [('hide.always_apps', '', 'Apps, in fullscreen.', {'kind': 'list', 'suggest': 'windows', 'hint': 'open now'})]),
        ('Never hides for', [('hide.never_apps', '', '', {'kind': 'list', 'suggest': 'windows', 'hint': 'open now'})]),
        ('Games', [('hide.game_apps', '', 'Apps that count as a game.', {'kind': 'list', 'suggest': 'windows', 'hint': 'open now'})]),
        ('Pages with videos', [('hide.video_sites', '', 'Patterns for their addresses.', {'kind': 'list'})]),
    ]),
    ('physics', 'Physics', 'Falling, throwing and bouncing.', [
        ('Falling', [('physics.gravity', 'Gravity', '', {'min': 200, 'max': 6000, 'step': 50, 'unit': 'px/s²'}),
                     ('physics.air_drag', 'Air drag', 'Slows her down sideways in the air.', {'min': 0, 'max': 4, 'step': 0.1, 'unit': '/s'}),
                     ('physics.ground_friction', 'Grip', 'How fast she stops sliding.', {'min': 0.5, 'max': 20, 'step': 0.5, 'unit': '/s'})]),
        ('Throwing', [('physics.throw_scale', 'Strength', 'Times the speed of the cursor.', {'min': 0, 'max': 3, 'step': 0.05, 'unit': '×'}),
                      ('physics.max_throw_speed', 'Fastest throw', '', {'min': 200, 'max': 6000, 'step': 50, 'unit': 'px/s'})]),
        ('Bouncing', [('physics.bounce_floor', 'On landing', '', {'min': 0, 'max': 0.9, 'step': 0.01}),
                      ('physics.bounce_min_speed', 'Only when faster than', '', {'min': 0, 'max': 4000, 'step': 50, 'unit': 'px/s'}),
                      ('physics.bounce_wall', 'Off the screen sides', '', {'min': 0, 'max': 0.9, 'step': 0.01}),
                      ('physics.bounce_ceiling', 'Off the top', '', {'min': 0, 'max': 0.9, 'step': 0.01})]),
        ('The bar at the top', [('physics.bar_overlap', 'She may overlap it', 'She needs this to stand on maximized windows.', {}),
                                ('physics.top_reserved', 'Its height', 'Auto: asks Hyprland.', {'min': -1, 'max': 100, 'step': 1, 'unit': 'px', 'names': {-1: 'auto'}})]),
    ]),
    ('system', 'System', 'Starting, files, and starting over.', [
        ('Now', [buttons('pause', 'hide', 'bigscreen', 'picture', 'reset')]),
        ('Starting', [AUTOSTART,
                      ('tray.enabled', 'Icon in the bar', 'Without it: right-click her for the menu.', {'restart': True}),
                      ('render.gpu', 'Graphics card', 'Intel keeps the NVIDIA card asleep.', {'choices': [('igpu', 'Intel'), ('default', 'Driver picks')], 'restart': True}),
                      buttons('restart', 'quit')]),
        ('Files', [buttons('open-settings', 'open-models', 'open-pictures', 'credits')]),
        ('Start over', [buttons('reset-all')]),
        ('For testing', [('debug.hud', 'Frame rate above her', '', {}),
                         ('debug.log_mouse', 'Log the mouse over her', '', {}),
                         ('debug.jumps', 'Log every jump of her hips', '', {})]),
        ('Not used any more', [('physics.min_headroom', 'Headroom', 'Kept so that older settings files stay valid.', {'min': 0, 'max': 2, 'step': 0.1}),
                               ('behavior.walk_min', 'Shortest walk', '', {'min': 0, 'max': 30, 'step': 1, 'unit': 's'}),
                               ('behavior.walk_max', 'Longest walk', '', {'min': 0, 'max': 30, 'step': 1, 'unit': 's'})]),
    ]),
]

# the tab of an option that is not described above, by its section
HOME = {'avatar': 'looks', 'clips': 'moves', 'look': 'looks', 'render': 'rates', 'life': 'life', 'physics': 'physics', 'behavior': 'behaviour', 'mind': 'behaviour',
        'dance': 'music', 'control': 'behaviour', 'sound': 'sound', 'timers': 'timers', 'bigscreen': 'screen', 'hide': 'screen', 'interact': 'touch', 'awareness': 'awareness', 'panel': 'looks', 'tray': 'system', 'debug': 'system'}
NOT_ROWS = {'avatar.model', 'sound.actions'}      # the cards on the Models tab; the per-action sound rows (sound_choices.toml, not settings)
TWICE = {'behavior.night_start', 'behavior.night_end'}       # her night is also her quiet hours: Behaviour and Awareness


def comments():
    """{'section.key': explanation} from the comments in the defaults file."""
    out = {}
    for sec, keys in cfg._default_lines().items():
        for key, lines in keys:
            out[f'{sec}.{key}'] = ' '.join(x.split('#', 1)[1].strip() for x in lines if '#' in x)
    return out


def _kind(value):
    return ('switch' if isinstance(value, bool) else 'slider' if isinstance(value, (int, float)) else 'list' if isinstance(value, list) else 'text')


def _row(spec, base, clips):
    """One row as the page gets it."""
    if isinstance(spec, dict):
        return dict(spec)
    name, label, note, more = spec
    sec, key = name.split('.')
    value = base[sec][key]
    row = {'key': name, 'label': label, 'note': note, 'default': value, 'kind': _kind(value), **{k: v for k, v in more.items() if not (k == 'note' and not v)}}
    if 'choices' in more:
        row['kind'] = 'choice'
        row['choices'] = [{'value': v, 'label': t} for v, t in (more['choices']() if callable(more['choices']) else more['choices'])]
    if 'names' in more:
        row['names'] = {str(k): v for k, v in more['names'].items()}
    if row['kind'] == 'clip':
        row['choices'] = [{'value': '', 'label': more.get('none', 'Automatic mix')}] + [{'value': c, 'label': c, 'off': not ok} for c, ok in clips(more.get('state') or key)]
    if row['kind'] == 'slider' and 'min' not in row and 'steps' not in row:      # nobody said: a range around the default
        top = max(1, abs(value) * 4)
        row.update(min=min(0, value), max=top, step=1 if isinstance(value, int) else round(top / 100, 3) or 0.01)
    row['whole'] = isinstance(value, int) and not isinstance(value, bool)
    return row


def described():
    """{'section.key': [tabs it is on]}"""
    out = {}
    for tab, _t, _n, groups in TABS:
        for _g, rows in groups:
            for r in rows:
                if not isinstance(r, dict):
                    out.setdefault(r[0], []).append(tab)
    return out


def build(clips):
    """The whole panel for the page. clips(state) -> [(label, is the file there)]."""
    base, notes, known = cfg.defaults(), comments(), described()
    tabs = []
    for tab, title, note, groups in TABS:
        gs = [{'title': g, 'rows': [_row(r, base, clips) for r in rows]} for g, rows in groups]
        rest = []
        for sec, keys in base.items():
            for key, value in keys.items():
                name = f'{sec}.{key}'
                if HOME.get(sec, 'system') == tab and name not in known and name not in NOT_ROWS:
                    more = _clip('', next((m[2] for m in CLIP_MENUS if m[1] == key), '')) if sec == 'clips' else {}
                    rest.append(_row((name, key.replace('_', ' ').capitalize(), notes.get(name, ''), more), base, clips))
        if rest:
            gs.append({'title': 'More', 'rows': rest})
        tabs.append({'id': tab, 'title': title, 'note': note, 'groups': gs})
    return {'tabs': tabs, 'defaults': base}
