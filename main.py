import cv2
from helpers import printError

cap = cv2.VideoCapture(0)

if not cap.isOpened():
  printError("Could not open camera.")
  exit()


while True:
  ret, frame = cap.read()
  if not ret:
    printError("Failed to grab frame.")
    break

  cv2.imshow("Camera feed", frame)

  if cv2.waitKey(1) & 0xFF == ord('q'):
    break

cap.release()
cv2.destroyAllWindows()