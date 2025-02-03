import cv2
from helpers import printError
import mediapipe as mp


mp_pose = mp.solutions.pose
mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils


# Initialize the Pose and Hand models
pose = mp_pose.Pose(min_detection_confidence=0.5, min_tracking_confidence=0.5)
hands = mp_hands.Hands(min_detection_confidence=0.5, min_tracking_confidence=0.5)



cap = cv2.VideoCapture(0)
cap.set(3, 1280)
cap.set(4, 720)

if not cap.isOpened():
  printError("Could not open camera.")
  exit()


while True:
  ret, frame = cap.read()
  if not ret:
    printError("Failed to grab frame.")
    break

  frame = cv2.flip(frame, 1)
  rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

  pose_results = pose.process(rgb_frame)
  hand_results = hands.process(rgb_frame)

  # Draw pose landmarks if detected
  if pose_results.pose_landmarks:
      mp_drawing.draw_landmarks(frame, pose_results.pose_landmarks, mp_pose.POSE_CONNECTIONS)

  # Draw hand landmarks if detected
  if hand_results.multi_hand_landmarks:
      for hand_landmarks in hand_results.multi_hand_landmarks:
          mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

          # Annotate palms (center of the hand)
          palm_x = hand_landmarks.landmark[mp_hands.HandLandmark.WRIST].x
          palm_y = hand_landmarks.landmark[mp_hands.HandLandmark.WRIST].y
          cv2.putText(frame, f"Palm: ({palm_x:.2f}, {palm_y:.2f})", 
                      (int(palm_x * frame.shape[1]), int(palm_y * frame.shape[0])),
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

  # Annotate feet (approximated by the ankle joints)
  if pose_results.pose_landmarks:
      left_ankle = pose_results.pose_landmarks.landmark[mp_pose.PoseLandmark.LEFT_ANKLE]
      right_ankle = pose_results.pose_landmarks.landmark[mp_pose.PoseLandmark.RIGHT_ANKLE]
      
      cv2.putText(frame, f"Left Ankle: ({left_ankle.x:.2f}, {left_ankle.y:.2f})", 
                  (int(left_ankle.x * frame.shape[1]), int(left_ankle.y * frame.shape[0])),
                  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

      cv2.putText(frame, f"Right Ankle: ({right_ankle.x:.2f}, {right_ankle.y:.2f})", 
                  (int(right_ankle.x * frame.shape[1]), int(right_ankle.y * frame.shape[0])),
                  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)




  cv2.imshow("MediaPipe Pose and Hand Tracking", frame)

  if cv2.waitKey(1) & 0xFF == ord('q'):
    break

cap.release()
cv2.destroyAllWindows()