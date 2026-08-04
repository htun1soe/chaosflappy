import sys, time, random, pygame, math, array
from collections import deque
import cv2 as cv
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# --- Initialization ---
pygame.init()
pygame.mixer.init(frequency=22050, size=-16, channels=1)

# Initialize Camera
VID_CAP = cv.VideoCapture(0)

# Fetch native resolution for true fullscreen
display_info = pygame.display.Info()
window_size = (display_info.current_w, display_info.current_h)
screen = pygame.display.set_mode(window_size, pygame.FULLSCREEN)

VIRTUAL_W, VIRTUAL_H = 400, 300
virtual_surface = pygame.Surface((VIRTUAL_W, VIRTUAL_H))

# Setup MediaPipe Face Landmarker
base_options = python.BaseOptions(model_asset_path='face_landmarker.task')
options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    output_face_blendshapes=False,
    output_facial_transformation_matrixes=False,
    num_faces=1
)
detector = vision.FaceLandmarker.create_from_options(options)

# --- bird fallback ---
def draw_procedural_bird():
    surface = pygame.Surface((20, 16), pygame.SRCALPHA)
    surface.fill((255, 255, 0)) # Body
    pygame.draw.rect(surface, (255, 255, 255), (12, 2, 4, 4)) # Eye
    pygame.draw.rect(surface, (0, 0, 0), (14, 4, 2, 2))      # Pupil
    pygame.draw.rect(surface, (255, 100, 0), (14, 8, 6, 4))   # Beak
    pygame.draw.rect(surface, (220, 220, 0), (2, 6, 8, 6))    # Wing
    return surface

# --- Pipe fallback ---
def draw_procedural_pipe():
    surface = pygame.Surface((45, VIRTUAL_H), pygame.SRCALPHA)
    surface.fill((34, 177, 76)) # Main green
    pygame.draw.rect(surface, (14, 90, 40), surface.get_rect(), 3) # Outer dark border
    pygame.draw.rect(surface, (181, 230, 29), (4, 0, 4, VIRTUAL_H)) # Retro highlight reflection strip
    return surface

# --- Sound Generation ---
def generate_square_wave(frequency, duration, volume=0.3):
    sample_rate = 22050
    num_samples = int(duration * sample_rate)
    buf = array.array('h', [0] * num_samples)
    samples_per_cycle = sample_rate / frequency if frequency > 0 else 1
    for i in range(num_samples):
        if (i % samples_per_cycle) < (samples_per_cycle / 2):
            buf[i] = int(32767 * volume)
        else:
            buf[i] = int(-32768 * volume)
    return pygame.mixer.Sound(buffer=buf)

# Load external assets or fallback safely
try:
    pygame.mixer.music.load("main.ogg")
    pygame.mixer.music.set_volume(0.3)      
    pygame.mixer.music.play(-1)             
    score_sound = pygame.mixer.Sound("score.mp3")
    game_over_sound = pygame.mixer.Sound("gameover.mp3")
    flawless_victory_sound = pygame.mixer.Sound("flawless_victory.mp3")
except:
    score_sound = generate_square_wave(880, 0.08, volume=0.2)
    game_over_sound = generate_square_wave(110, 0.5, volume=0.4)
    chaos_alert_sound = generate_square_wave(200, 0.4, volume=0.5)
    warning_sound = generate_square_wave(400, 0.15, volume=0.4)
    
    def play_fallback_victory():
        notes = [261.63, 329.63, 392.00, 523.25, 659.25, 783.99, 1046.50]
        for note in notes:
            generate_square_wave(note, 0.12, volume=0.25).play()
            pygame.time.wait(100)
        generate_square_wave(1046.50, 0.6, volume=0.3).play()
    flawless_victory_sound = None

def play_win_sequence():
    global flawless_victory_sound
    try:
        if flawless_victory_sound:
            flawless_victory_sound.play()
        else:
            play_fallback_victory()
    except:
        pass

# ---  Asset Initialization ---
try:
    bird_img = pygame.image.load("bird_sprite.png")
except:
    bird_img = draw_procedural_bird()

bird_target_height = int(VIRTUAL_H * 0.09)
bird_aspect_ratio = bird_img.get_width() / bird_img.get_height()
bird_img = pygame.transform.scale(bird_img, (int(bird_target_height * bird_aspect_ratio), bird_target_height))
bird_frame = bird_img.get_rect()

try:
    pipe_img = pygame.image.load("pipe_sprite_single.png")
    pipe_img = pygame.transform.scale(pipe_img, (45, VIRTUAL_H))
except:
    pipe_img = draw_procedural_pipe()

pipe_starting_template = pipe_img.get_rect()
pipe_frames = deque()

# --- Retro Scrolling Background  ---
retro_bg = pygame.Surface((VIRTUAL_W * 2, VIRTUAL_H))
retro_bg.fill((113, 197, 207)) 

for _ in range(12):
    cx = random.randint(0, VIRTUAL_W * 2)
    cy = random.randint(10, int(VIRTUAL_H * 0.4))
    pygame.draw.rect(retro_bg, (255, 255, 255), (cx, cy, 50, 20))
    pygame.draw.rect(retro_bg, (255, 255, 255), (cx+10, cy-10, 30, 40))

for bx in range(0, VIRTUAL_W * 2, 40):
    bh = random.randint(40, 110)
    pygame.draw.rect(retro_bg, (143, 211, 174), (bx, VIRTUAL_H - 20 - bh, 40, bh))
    pygame.draw.rect(retro_bg, (100, 180, 140), (bx, VIRTUAL_H - 20 - bh, 40, bh), 2)

pygame.draw.rect(retro_bg, (222, 216, 149), (0, VIRTUAL_H - 20, VIRTUAL_W * 2, 20)) 
pygame.draw.rect(retro_bg, (115, 191, 46), (0, VIRTUAL_H - 26, VIRTUAL_W * 2, 6))  

# --- Game Variables & States ---
WIN_GOAL = 3 
bird_speed_multiplier = 2.4
game_state = "START"
CHAOS_DURATION = 3.5 
victory_snapshot = None  
frame_buffer = deque(maxlen=30)
next_hazard_type = "MOVING PIPE"

def reset_game():
    global score, stage, pipe_frames, game_clock, pipeSpawnTimer, time_between_pipe_spawn, didUpdateScore, bird_frame
    global current_chaos, chaos_end_time, last_chaos_score, bg_scroll_x, warning_timer, active_warning, victory_snapshot, frame_buffer, next_hazard_type
    score = 0
    stage = 1
    pipe_frames.clear()
    game_clock = time.time()
    pipeSpawnTimer = 0
    time_between_pipe_spawn = 37 
    didUpdateScore = False
    bird_frame.center = (VIRTUAL_W // 6, VIRTUAL_H // 2)
    
    current_chaos = None
    chaos_end_time = 0
    last_chaos_score = 0
    bg_scroll_x = 0
    warning_timer = 0
    active_warning = ""
    victory_snapshot = None
    frame_buffer.clear()
    next_hazard_type = random.choice(["MOVING PIPE", "SCREEN SHAKE"])

reset_game()

dist_between_pipes = 130
pipe_velocity = lambda: dist_between_pipes / time_between_pipe_spawn

def draw_text_retro(surface, text, font_size, x, y, color=(255, 255, 255), center=False):
    fonts = ["Courier New", "Lucida Console", "Impact", "Arial"]
    font = pygame.font.SysFont(fonts, font_size, bold=True)
    shadow_surf = font.render(text, False, (0, 0, 0))
    text_surf = font.render(text, False, color)
    rect = text_surf.get_rect()
    if center: rect.center = (x, y)
    else: rect.topleft = (x, y)
    surface.blit(shadow_surf, (rect.x + 2, rect.y + 2))
    surface.blit(text_surf, rect)

scanline_surf = pygame.Surface(window_size, pygame.SRCALPHA)
for y in range(0, window_size[1], 4): 
    pygame.draw.line(scanline_surf, (0, 0, 0, 55), (0, y), (window_size[0], y))

# --- Crown & Sunglasses Overlay ---
def draw_crown_and_glasses(surface, face_landmarks, img_w, img_h):
    drawn_successfully = False
    if face_landmarks:
        face = face_landmarks[0]
        try:
            forehead_x = int(face[10].x * img_w)
            forehead_y = int(face[10].y * img_h)
            
            left_eye_x = int(face[33].x * img_w)
            left_eye_y = int(face[33].y * img_h)
            right_eye_x = int(face[263].x * img_w)
            right_eye_y = int(face[263].y * img_h)
            
            eye_center_x = (left_eye_x + right_eye_x) // 2
            eye_center_y = (left_eye_y + right_eye_y) // 2
            eye_dist = abs(right_eye_x - left_eye_x)
            
            lens_w = max(int(eye_dist * 0.7), 20)
            lens_h = max(int(lens_w * 0.5), 10)
            
            left_lens_rect = pygame.Rect(left_eye_x - lens_w // 2, eye_center_y - lens_h // 2, lens_w, lens_h)
            right_lens_rect = pygame.Rect(right_eye_x - lens_w // 2, eye_center_y - lens_h // 2, lens_w, lens_h)
            
            pygame.draw.rect(surface, (10, 10, 20), left_lens_rect, border_radius=3)
            pygame.draw.rect(surface, (0, 255, 255), left_lens_rect, 2, border_radius=3)
            
            pygame.draw.rect(surface, (10, 10, 20), right_lens_rect, border_radius=3)
            pygame.draw.rect(surface, (0, 255, 255), right_lens_rect, 2, border_radius=3)
            
            pygame.draw.line(surface, (0, 255, 255), (left_lens_rect.right, eye_center_y), (right_lens_rect.left, eye_center_y), 3)

            crown_w = int(eye_dist * 1.8)
            crown_h = int(crown_w * 0.6)
            crown_cx = eye_center_x
            crown_cy = forehead_y - int(crown_h * 0.8)
            
            pts = [
                (crown_cx - crown_w // 2, crown_cy + crown_h),
                (crown_cx + crown_w // 2, crown_cy + crown_h),
                (crown_cx + crown_w // 2, crown_cy + int(crown_h * 0.3)),
                (crown_cx + crown_w // 4, crown_cy + crown_h),
                (crown_cx, crown_cy),
                (crown_cx - crown_w // 4, crown_cy + crown_h),
                (crown_cx - crown_w // 2, crown_cy + int(crown_h * 0.3))
            ]
            
            pygame.draw.polygon(surface, (255, 215, 0), pts)
            pygame.draw.polygon(surface, (200, 150, 0), pts, 2)
            
            pygame.draw.circle(surface, (255, 0, 0), (crown_cx - crown_w // 4, crown_cy + int(crown_h * 0.7)), 3)
            pygame.draw.circle(surface, (0, 255, 255), (crown_cx, crown_cy + int(crown_h * 0.7)), 3)
            pygame.draw.circle(surface, (0, 255, 0), (crown_cx + crown_w // 4, crown_cy + int(crown_h * 0.7)), 3)
            drawn_successfully = True
        except:
            pass

    if not drawn_successfully:
        cx, cy = img_w // 2, img_h // 2
        eye_dist = int(img_w * 0.25)
        
        lens_w = int(eye_dist * 0.7)
        lens_h = int(lens_w * 0.5)
        left_lens_rect = pygame.Rect(cx - eye_dist//2 - lens_w//2, cy - lens_h//2, lens_w, lens_h)
        right_lens_rect = pygame.Rect(cx + eye_dist//2 - lens_w//2, cy - lens_h//2, lens_w, lens_h)
        
        pygame.draw.rect(surface, (10, 10, 20), left_lens_rect, border_radius=3)
        pygame.draw.rect(surface, (0, 255, 255), left_lens_rect, 2, border_radius=3)
        pygame.draw.rect(surface, (10, 10, 20), right_lens_rect, border_radius=3)
        pygame.draw.rect(surface, (0, 255, 255), right_lens_rect, 2, border_radius=3)
        pygame.draw.line(surface, (0, 255, 255), (left_lens_rect.right, cy), (right_lens_rect.left, cy), 3)

        crown_w = int(eye_dist * 2.2)
        crown_h = int(crown_w * 0.6)
        crown_cy = cy - int(img_h * 0.28)
        pts = [
            (cx - crown_w // 2, crown_cy + crown_h),
            (cx + crown_w // 2, crown_cy + crown_h),
            (cx + crown_w // 2, crown_cy + int(crown_h * 0.3)),
            (cx + crown_w // 4, crown_cy + crown_h),
            (cx, crown_cy),
            (cx - crown_w // 4, crown_cy + crown_h),
            (cx - crown_w // 2, crown_cy + int(crown_h * 0.3))
        ]
        pygame.draw.polygon(surface, (255, 215, 0), pts)
        pygame.draw.polygon(surface, (200, 150, 0), pts, 2)

# --- Main Game Loop ---
while True:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            VID_CAP.release(); pygame.quit(); sys.exit()
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                VID_CAP.release(); pygame.quit(); sys.exit()
            if event.key == pygame.K_SPACE:
                if game_state in ["START", "GAME_OVER", "WIN"]:
                    reset_game()
                    game_state = "PLAYING"
                    try: pygame.mixer.music.play(-1)
                    except: pass

    ret, frame = VID_CAP.read()
    if not ret: continue

    rgb_frame = cv.cvtColor(frame, cv.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
    detection_result = detector.detect(mp_image)

    if game_state == "PLAYING":
        frame_buffer.append(rgb_frame.copy())
        bg_scroll_x -= 1.5
        if bg_scroll_x <= -VIRTUAL_W:
            bg_scroll_x = 0
            
    virtual_surface.blit(retro_bg, (bg_scroll_x, 0))

    if game_state == "PLAYING":
        if time.time() > chaos_end_time:
            current_chaos = None

        if score > 0 and score % 2 == 0 and score != last_chaos_score:
            if next_hazard_type == "SCREEN SHAKE":
                current_chaos = "SHAKE"
                if len(pipe_frames) > 0:
                    pipe_frames[-1][2] = True 
            else:
                current_chaos = "BLOCKER"
                
            chaos_end_time = time.time() + CHAOS_DURATION
            last_chaos_score = score
            active_warning = f"⚠️ CHALLENGE: {next_hazard_type}!"
            warning_timer = 90 
            next_hazard_type = random.choice(["MOVING PIPE", "SCREEN SHAKE"])
            try: chaos_alert_sound.play()
            except: pass

        if detection_result.face_landmarks:
            first_face = detection_result.face_landmarks[0]
            marker = first_face[94].y

            bird_frame.centery = int((marker - 0.5) * bird_speed_multiplier * VIRTUAL_H + VIRTUAL_H/2)
            if bird_frame.top < 0: bird_frame.y = 0
            if bird_frame.bottom > VIRTUAL_H - 20: bird_frame.bottom = VIRTUAL_H - 20 

        for pf in pipe_frames:
            pf[0].x -= pipe_velocity()
            pf[1].x -= pipe_velocity()
            
            if pf[2]: 
                base_y = pf[3]
                amplitude = pf[4]
                speed = pf[5]
                phase = pf[6]
                gap_size = pf[7]
                
                offset = math.sin(time.time() * speed + phase) * amplitude
                pf[0].y = (base_y + offset) - pipe_img.get_height()
                pf[1].y = (base_y + offset) + gap_size

        if len(pipe_frames) > 0 and pipe_frames[0][0].right < 0:
            pipe_frames.popleft()

        virtual_surface.blit(bird_img, bird_frame)
        
        checker = True
        for pf in pipe_frames:
            if pf[0].left <= bird_frame.centerx <= pf[0].right:
                checker = False
                if not didUpdateScore:
                    score += 1
                    score_sound.play()      
                    didUpdateScore = True
                    if score >= WIN_GOAL:
                        game_state = "WIN"
                        try: pygame.mixer.music.stop()
                        except: pass
                        play_win_sequence()
                        
                        if len(frame_buffer) > 10:
                            target_index = len(frame_buffer) // 2
                            source_frame = frame_buffer[target_index]
                        else:
                            source_frame = frame_buffer[-1] if frame_buffer else rgb_frame

                        pip_w, pip_h = 240, 180
                        snap_cam = cv.resize(source_frame, (pip_w, pip_h))
                        snap_cam = cv.flip(snap_cam, 1).swapaxes(0, 1)
                        victory_snapshot = pygame.surfarray.make_surface(snap_cam)
                        
                        mp_snap_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=source_frame)
                        snap_detection = detector.detect(mp_snap_image)
                        draw_crown_and_glasses(victory_snapshot, snap_detection.face_landmarks if snap_detection else None, pip_w, pip_h)
                        
            virtual_surface.blit(pygame.transform.flip(pipe_img, False, True), pf[0])
            virtual_surface.blit(pipe_img, pf[1])
            
        if checker: didUpdateScore = False

        # PERFECT PIXEL-ACCURATE COLLISION MASKING
        collision_detected = False
        bird_mask = pygame.mask.from_surface(bird_img)
        
        for pf in pipe_frames:
            top_flipped = pygame.transform.flip(pipe_img, False, True)
            
            top_offset = (pf[0].x - bird_frame.x, pf[0].y - bird_frame.y)
            top_mask = pygame.mask.from_surface(top_flipped)
            if bird_mask.overlap(top_mask, top_offset):
                collision_detected = True
                break
                
            bot_offset = (pf[1].x - bird_frame.x, pf[1].y - bird_frame.y)
            bot_mask = pygame.mask.from_surface(pipe_img)
            if bird_mask.overlap(bot_mask, bot_offset):
                collision_detected = True
                break

        if collision_detected:
            game_state = "GAME_OVER"
            try: pygame.mixer.music.stop()
            except: pass
            game_over_sound.play()

        if pipeSpawnTimer == 0:
            top = pipe_starting_template.copy()
            
            gap_size = int(VIRTUAL_H * 0.31) 
            min_gap = int(VIRTUAL_H * 0.09)
            max_gap = VIRTUAL_H - gap_size - min_gap
            
            base_gap_position = random.randint(min_gap, max_gap) if max_gap >= min_gap else min_gap
            
            top.x = VIRTUAL_W
            top.y = base_gap_position - pipe_img.get_height() 
            bottom = pipe_starting_template.copy()
            bottom.x, bottom.y = VIRTUAL_W, base_gap_position + gap_size 
            
            is_moving = score >= 1 and (random.random() < 0.55 or current_chaos == "SHAKE") 
            
            amplitude = 0
            if is_moving:
                amp_up = base_gap_position - min_gap
                amp_down = max_gap - base_gap_position
                amplitude = min(amp_up, amp_down, VIRTUAL_H * 0.14) 
                
                active_warning = "⚠️ HAZARD: MOVING PIPE!"
                warning_timer = 70 
                try: warning_sound.play()
                except: pass
                
            speed = random.uniform(2.2, 3.5) 
            phase = random.uniform(0, math.pi * 2) 
            
            pipe_frames.append([top, bottom, is_moving, base_gap_position, amplitude, speed, phase, gap_size])

        pipeSpawnTimer += 1
        if pipeSpawnTimer >= time_between_pipe_spawn: 
            pipeSpawnTimer = 0

        draw_text_retro(virtual_surface, f"SCORE {score:02d}/{WIN_GOAL:02d}", 14, 12, 10, (255, 255, 255))
        draw_text_retro(virtual_surface, f"PLAYING", 12, VIRTUAL_W/2, 10, (255, 255, 255), center=True)

        if warning_timer > 0:
            warning_timer -= 1
            if warning_timer % 12 < 6:
                pygame.draw.rect(virtual_surface, (255, 0, 0), (0, 0, VIRTUAL_W, VIRTUAL_H), 4)
                draw_text_retro(virtual_surface, active_warning, 12, VIRTUAL_W - 10, 24, (255, 255, 0))

        if current_chaos:
            time_left = int(chaos_end_time - time.time()) + 1
            draw_text_retro(virtual_surface, f"CHALLENGE ACTIVE ({time_left}s)", 10, VIRTUAL_W / 2, 26, (255, 200, 0), center=True)
            
            if current_chaos == "BLOCKER":
                draw_text_retro(virtual_surface, "INTENSE STREAK!", 36, VIRTUAL_W/2, VIRTUAL_H/2, (255, 100, 255), center=True)

    elif game_state == "START":
        dim = pygame.Surface((VIRTUAL_W, VIRTUAL_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        virtual_surface.blit(dim, (0, 0))
        draw_text_retro(virtual_surface, "CHAOS FLAPPER", 32, VIRTUAL_W/2, VIRTUAL_H/2 - 25, (255, 50, 50), center=True)
        draw_text_retro(virtual_surface, "PLAY [SPACEBAR]", 16, VIRTUAL_W/2, VIRTUAL_H/2 + 25, (255, 255, 255), center=True)

    elif game_state == "GAME_OVER":
        dim = pygame.Surface((VIRTUAL_W, VIRTUAL_H), pygame.SRCALPHA)
        dim.fill((80, 0, 0, 160))
        virtual_surface.blit(dim, (0, 0))
        draw_text_retro(virtual_surface, "GAME OVER", 36, VIRTUAL_W/2, VIRTUAL_H/2 - 30, (255, 50, 50), center=True)
        draw_text_retro(virtual_surface, f"FINAL SCORE: {score:02d}/{WIN_GOAL:02d}", 16, VIRTUAL_W/2, VIRTUAL_H/2 + 15, (255, 255, 255), center=True)

    elif game_state == "WIN":
        dim = pygame.Surface((VIRTUAL_W, VIRTUAL_H), pygame.SRCALPHA)
        dim.fill((0, 40, 80, 180)) 
        virtual_surface.blit(dim, (0, 0))
        draw_text_retro(virtual_surface, "* FLAWLESS VICTORY *", 24, VIRTUAL_W/2, VIRTUAL_H - 55, (50, 255, 150), center=True)
        draw_text_retro(virtual_surface, "PRESS [SPACEBAR] TO REPLAY", 12, VIRTUAL_W/2, VIRTUAL_H - 25, (255, 255, 255), center=True)

    # --- Upscaling & Screen Shake Handling ---
    upscaled_surface = pygame.transform.scale(virtual_surface, window_size)
    
    shake_x, shake_y = 0, 0
    if current_chaos == "SHAKE":
        shake_x = random.randint(-25, 25)
        shake_y = random.randint(-25, 25)
        screen.fill((0, 0, 0))

    screen.blit(upscaled_surface, (shake_x, shake_y))
    screen.blit(scanline_surf, (0, 0))

    pip_w, pip_h = 240, 180 
    
    if game_state == "WIN" and victory_snapshot:
        circle_size = 160
        
        snap_w, snap_h = victory_snapshot.get_size()
        crop_size = min(snap_w, snap_h)
        crop_x = (snap_w - crop_size) // 2
        crop_y = (snap_h - crop_size) // 2
        cropped_snap = victory_snapshot.subsurface(pygame.Rect(crop_x, crop_y, crop_size, crop_size))
        resized_snap = pygame.transform.scale(cropped_snap, (circle_size, circle_size))
        
        round_portrait = pygame.Surface((circle_size, circle_size), pygame.SRCALPHA)
        round_portrait.fill((0, 0, 0, 0))
        
        mask_surf = pygame.Surface((circle_size, circle_size), pygame.SRCALPHA)
        pygame.draw.circle(mask_surf, (255, 255, 255, 255), (circle_size // 2, circle_size // 2), circle_size // 2)
        
        round_portrait.blit(resized_snap, (0, 0))
        round_portrait.blit(mask_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        
        frame_border_width = 8
        framed_surf = pygame.Surface((circle_size + (frame_border_width * 2), circle_size + (frame_border_width * 2)), pygame.SRCALPHA)
        
        center_x = framed_surf.get_width() // 2
        center_y = framed_surf.get_height() // 2
        radius = (circle_size // 2) + 2
        
        pygame.draw.circle(framed_surf, (20, 20, 35), (center_x, center_y), radius + 6)
        pygame.draw.circle(framed_surf, (0, 255, 255), (center_x, center_y), radius + 2, 4)
        pygame.draw.circle(framed_surf, (255, 215, 0), (center_x, center_y), radius, 2)
        
        framed_surf.blit(round_portrait, (frame_border_width, frame_border_width))
        
        font_pip = pygame.font.SysFont(["Courier New", "Arial"], 13, bold=True)
        title_tag = font_pip.render("[ WINNER ]", True, (0, 255, 255), (15, 15, 25))
        
        top_center_x = (window_size[0] - framed_surf.get_width()) // 2
        top_center_y = int(window_size[1] * 0.12) 
        screen.blit(framed_surf, (top_center_x, top_center_y))
        screen.blit(title_tag, (top_center_x + (framed_surf.get_width() - title_tag.get_width()) // 2, top_center_y - 6))

    else:
        try:
            club_img = pygame.image.load("mtu_science_club.png")
            club_img = pygame.transform.scale(club_img, (pip_w, pip_h))
            pip_surf = club_img
        except:
            clear_cam = cv.resize(rgb_frame, (pip_w, pip_h))
            clear_cam = cv.flip(clear_cam, 1).swapaxes(0, 1) 
            pip_surf = pygame.surfarray.make_surface(clear_cam)
        
        frame_border_width = 10
        framed_surf = pygame.Surface((pip_w + (frame_border_width * 2), pip_h + (frame_border_width * 2) + 22), pygame.SRCALPHA)
        
        pygame.draw.rect(framed_surf, (245, 245, 245), framed_surf.get_rect(), border_radius=6)
        pygame.draw.rect(framed_surf, (180, 180, 180), framed_surf.get_rect(), 2, border_radius=6)
        
        photo_rect = pygame.Rect(frame_border_width, frame_border_width, pip_w, pip_h)
        pygame.draw.rect(framed_surf, (255, 255, 255), photo_rect)
        framed_surf.blit(pip_surf, (frame_border_width, frame_border_width))
        pygame.draw.rect(framed_surf, (100, 100, 100), photo_rect, 1)
        
        banner_rect = pygame.Rect(frame_border_width - 2, frame_border_width + pip_h + 4, pip_w + 4, 24)
        pygame.draw.rect(framed_surf, (255, 255, 255), banner_rect, border_radius=4)
        pygame.draw.rect(framed_surf, (30, 144, 255), banner_rect, 2, border_radius=4)
        
        font_club = pygame.font.SysFont(["Courier New", "Arial"], 11, bold=True)
        club_text = font_club.render("MTU SCIENCE AND TECH CLUB", True, (15, 15, 35))
        framed_surf.blit(club_text, (banner_rect.x + (banner_rect.width - club_text.get_width()) // 2, banner_rect.y + 5))
        
        font_pip = pygame.font.SysFont(["Courier New", "Arial"], 13, bold=True)
        title_tag = font_pip.render("[ PLAYER CAM ]", True, (0, 255, 255), (15, 15, 25))
        
        pip_x = window_size[0] - framed_surf.get_width() - 30
        pip_y = 30
        
        screen.blit(framed_surf, (pip_x, pip_y))
        screen.blit(title_tag, (pip_x + 24, pip_y - 6))

    pygame.display.flip()