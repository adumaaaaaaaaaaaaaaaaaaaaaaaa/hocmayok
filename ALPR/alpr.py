import cv2
import easyocr
import datetime
import base64
import numpy as np
from ultralytics import YOLO

class ALPRSystem:
    def __init__(self, yolo_model_path="best.pt", log_file="alpr_log.txt"):
        """
        Khởi tạo hệ thống ALPR
        :param yolo_model_path: Đường dẫn tới mô hình YOLO (ví dụ weights YOLOv8 đã train cho biển số)
        :param log_file: Tên file log để lưu quá trình nhận diện
        """
        # Load mô hình YOLO (ở đây dùng YOLOv8 của Ultralytics, nền tảng PyTorch)
        try:
            self.model = YOLO(yolo_model_path)
            print(f"[INFO] Đã nạp thành công mô hình YOLO từ: {yolo_model_path}")
        except Exception as e:
            print(f"[WARNING] Không thể tải mô hình YOLO ({yolo_model_path}). Lỗi: {e}")
            print("[INFO] Bạn có thể cần chạy lệnh tải YOLO như `yolov8n.pt` trước hoặc train weights riêng trên tập biển số.")
            self.model = None

        # Load mô hình nhận diện chữ EasyOCR (Chỉ dùng tiếng Anh cho biển số, ưu tiên GPU nếu có)
        try:
            self.reader = easyocr.Reader(['en'], gpu=False) # Bật gpu=True nếu máy có card rời NVIDIA
            print("[INFO] Đã khởi tạo thành công EasyOCR module ghi chữ.")
        except Exception as e:
            print(f"[ERROR] Không thể khởi tạo EasyOCR: {e}")
            self.reader = None

        self.log_file = log_file

    def _log_result(self, plate_text, timestamp):
        """
        Lưu kết quả nhận diện vào file log
        """
        log_entry = f"Biển số phát hiện: {plate_text}\nThời gian: {timestamp}\n--------------------\n"
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(log_entry)

    def _normalize_by_color(self, raw_text, color):
        """
        Chuẩn hóa biển số xe Việt Nam và sửa lỗi OCR cơ bản dựa vào màu nền.
        màu biển -> loại biển -> regex/logic riêng -> chuẩn hóa riêng
        """
        # Giữ lại một số ký tự đặc biệt có thể bị đọc nhầm từ L hoặc I
        text = "".join(e for e in raw_text if e.isalnum() or e in "[()|")
        if len(text) < 4:
            return text
            
        def fix_numbers(s):
            return s.replace('O', '0').replace('B', '8').replace('S', '5').replace('Z', '2').replace('I', '1').replace('A', '4').replace('Q', '0').replace('D', '0').replace('G', '6').replace('[', '1').replace('(', '1').replace('|', '1')
            
        def fix_letters(s):
            res = s.replace('[', 'L').replace('(', 'L').replace('|', 'I').replace('}', 'I')
            return res.replace('0', 'O').replace('8', 'B').replace('5', 'S').replace('2', 'Z').replace('1', 'I').replace('4', 'A').replace('6', 'G')

        try:
            if color == "đỏ":
                letters = fix_letters(text[:2])
                numbers = fix_numbers(text[2:])
                return f"{letters}-{numbers}"
                
            elif color == "xanh":
                # Đối với biển xanh, thường là ô tô cơ quan nhà nước (NN-A-XXXX)
                # Hoặc xe máy (NN-A1-XXXX)
                prov = fix_numbers(text[:2])
                # Ký tự thứ 3 (index 2) luôn là chữ
                series_char = fix_letters(text[2:3])
                
                idx = 3
                series_num = ""
                # Nếu chuỗi còn dài và ký tự thứ 4 có vẻ là số/seri xe máy
                if len(text) >= 8 and (text[3].isdigit() or text[3] in "012345678"):
                    series_num = fix_numbers(text[3:4])
                    idx = 4
                
                numbers = fix_numbers(text[idx:])
                if len(numbers) == 5:
                    numbers = f"{numbers[:3]}.{numbers[3:]}"
                return f"{prov}{series_char}{series_num}-{numbers}"
                
            else: # trắng hoặc vàng
                prov = fix_numbers(text[:2])
                # Ký tự thứ 3 (index 2) luôn là chữ cái seri
                series_letter = fix_letters(text[2:3])
                
                idx = 3
                extra_chars = ""
                
                # Check Ngoại giao / Tổ chức quốc tế (NN, NG, QT)
                if series_letter == 'N' and idx < len(text) and fix_letters(text[idx]) in ['N', 'G', 'T']:
                    extra_chars = fix_letters(text[idx])
                    idx += 1
                    numbers = fix_numbers(text[idx:])
                    if len(numbers) >= 5:
                        return f"{prov}-{series_letter}{extra_chars}-{numbers[:3]}-{numbers[3:]}"
                    return f"{prov}-{series_letter}{extra_chars}-{numbers}"

                # Kiểm tra xe máy vs ô tô: 
                # Nếu ký tự thứ 4 là chữ/số và độ dài còn lại đủ cho xe máy
                if idx < len(text):
                    char = text[idx]
                    # Nếu là xe máy (NN-XN): char thứ 4 là số
                    if len(text) >= 8 and (char.isdigit() or char in "0123456789"):
                        extra_chars = fix_numbers(char)
                    # Nếu là ô tô đời cũ hoặc seri 2 chữ (hiếm): char thứ 4 là chữ
                    elif len(text) >= 9 and char.isalpha():
                        extra_chars = fix_letters(char)
                    else:
                        # Có thể char này đã thuộc về phần số của ô tô biển 5 số
                        # Không gán cho extra_chars, để nó lọt vào phần numbers
                        idx -= 1
                    idx += 1

                numbers = fix_numbers(text[idx:])
                if len(numbers) == 5:
                    numbers = f"{numbers[:3]}.{numbers[3:]}"
                elif len(numbers) > 5: # Trường hợp bị dính ký tự rác phía sau
                    numbers = numbers[:5]
                    numbers = f"{numbers[:3]}.{numbers[3:]}"
                    
                return f"{prov}{series_letter}{extra_chars}-{numbers}"
                
        except Exception:
            return text

    def _detect_plate_color(self, crop_img):
        """
        Nhận diện màu sắc biển số dựa vào phổ màu HSV.
        Cải tiến để tránh nhầm lẫn màu trắng (shadow) sang xanh.
        """
        hsv = cv2.cvtColor(crop_img, cv2.COLOR_BGR2HSV)
        
        # Tăng ngưỡng saturation cho Blue để tránh bắt nhầm vùng xám/bóng
        # Masks cho màu Vàng
        lower_yellow = np.array([15, 60, 60])
        upper_yellow = np.array([35, 255, 255])
        yellow_mask = cv2.inRange(hsv, lower_yellow, upper_yellow)
        
        # Masks cho màu Xanh lam (Tăng S từ 50 lên 100 để chắc chắn hơn)
        lower_blue = np.array([90, 100, 50])
        upper_blue = np.array([130, 255, 255])
        blue_mask = cv2.inRange(hsv, lower_blue, upper_blue)
        
        # Masks cho màu Đỏ
        lower_red1 = np.array([0, 70, 50])
        upper_red1 = np.array([10, 255, 255])
        lower_red2 = np.array([170, 70, 50])
        upper_red2 = np.array([180, 255, 255])
        red_mask = cv2.bitwise_or(cv2.inRange(hsv, lower_red1, upper_red1), cv2.inRange(hsv, lower_red2, upper_red2))
        
        # Đếm pixel
        y_pix = cv2.countNonZero(yellow_mask)
        b_pix = cv2.countNonZero(blue_mask)
        r_pix = cv2.countNonZero(red_mask)
        
        total_pix = crop_img.shape[0] * crop_img.shape[1]
        
        colors = {"vàng": y_pix, "xanh": b_pix, "đỏ": r_pix}
        dominant_color = max(colors, key=colors.get)
        
        # Tăng ngưỡng tỷ lệ diện tích từ 10% lên 15% để loại bỏ nhiễu
        if colors[dominant_color] > (total_pix * 0.15):
            return dominant_color
        return "trắng"

    def extract_text_from_plate(self, plate_img):
        """
        Xử lý ảnh vùng biển số xe và trích xuất chuỗi ký tự bằng OCR.
        Trả về dict chứa thông tin chi tiết
        """
        gray = cv2.cvtColor(plate_img, cv2.COLOR_BGR2GRAY)
        color = self._detect_plate_color(plate_img)

        # Trích xuất phân loại màu sắc
        plate_type = "unknown"
        rule_desc = "Không xác định"
        if color == "trắng":
            plate_type = "civilian"
            rule_desc = "Xe cá nhân / Doanh nghiệp"
        elif color == "vàng":
            plate_type = "commercial"
            rule_desc = "Xe kinh doanh vận tải"
        elif color == "xanh":
            plate_type = "government"
            rule_desc = "Xe cơ quan nhà nước"
        elif color == "đỏ":
            plate_type = "military"
            rule_desc = "Xe quân đội"

        ans = {
            "plate_raw": "",
            "plate_normalized": "",
            "plate_color": color,
            "plate_type": plate_type,
            "rule_description": rule_desc,
            "ocr_prob": 0.0
        }

        try:
            if getattr(self, "reader", None) is None:
                ans["plate_normalized"] = "Lỗi OCR Engine"
                return ans
                
            result = self.reader.readtext(gray)
            if not result:
                return ans
                
            raw_text = " ".join([res[1] for res in result]).strip()
            ocr_probs = [res[2] for res in result]
            ocr_prob = sum(ocr_probs) / len(ocr_probs)
            
            cleaned_text = "".join(e for e in raw_text if e.isalnum() or e == '-' or e == ' ')
            
            if len(cleaned_text.replace(" ", "")) >= 4:
                final_text = self._normalize_by_color(cleaned_text, color)
            else:
                final_text = cleaned_text.strip()
                
            ans["plate_raw"] = raw_text
            ans["plate_normalized"] = final_text
            ans["ocr_prob"] = float(ocr_prob)
            
            # Cập nhật thông tin biển ngoại giao
            if color == "trắng" and any(x in final_text for x in ["NN", "NG", "QT"]):
                ans["plate_type"] = "diplomatic"
                ans["rule_description"] = "Xe ngoại giao / Tổ chức quốc tế"
                
            return ans
        except Exception as e:
            print(f"[OCR ERROR] {e}")
            ans["plate_normalized"] = "Lỗi OCR"
            return ans

    def detect_and_recognize(self, frame):
        """
        Nhận diện biển số và thực hiện OCR trên frame (ảnh/video)
        => Pipeline: Image -> Detect YOLO -> Crop -> Text Detector/OCR
        """
        detected_info = []
        if self.model is None:
            return frame, detected_info

        # Detect bằng YOLO
        results = self.model(frame, verbose=False)
        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                # Lấy tọa độ bounding box
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                confidence = float(box.conf[0])
                
                # Bỏ qua nếu độ tin cậy quá thấp
                if confidence < 0.5:
                    continue

                # Cắt vùng biển số (CROP)
                plate_crop = frame[y1:y2, x1:x2]

                if plate_crop.size == 0:
                    continue

                # Sử dụng OCR để đọc chữ/số ở phân đoạn crop
                ocr_data = self.extract_text_from_plate(plate_crop)
                raw_text = str(ocr_data.get("plate_raw", ""))
                plate_text = str(ocr_data.get("plate_normalized", ""))
                plate_color = str(ocr_data.get("plate_color", ""))
                ocr_prob = float(ocr_data.get("ocr_prob", 0.0))

                # Toán pháp kết hợp tỷ lệ confidence
                base_conf = float(confidence) * 0.4 + ocr_prob * 0.6
                if len(plate_text) < 6:
                    base_conf *= 0.8
                confidence_percent = round(base_conf * 100, 1)
                
                # Quản lý sự nghi ngờ và đảm bảo an toàn
                if confidence_percent >= 80 and len(plate_text) >= 7:
                    status = "valid"
                    notes = "Rõ ràng, khớp định dạng"
                elif confidence_percent >= 55 or len(plate_text) >= 5:
                    status = "suspected"
                    notes = "Độ tin cậy trung bình, chờ người dùng xác minh hoặc cần thêm frame"
                else:
                    status = "invalid"
                    notes = "Chất lượng kém, không đủ dữ liệu / Đã loại bỏ"

                # Format theo yêu cầu
                current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                out_dict = {
                    "plate_raw": raw_text,
                    "plate_normalized": plate_text if status != "invalid" else "",
                    "plate_color": plate_color,
                    "plate_type": str(ocr_data.get("plate_type", "unknown")),
                    "rule_description": str(ocr_data.get("rule_description", "")),
                    "detected_at": current_time,
                    "confidence_percent": f"{confidence_percent}%",
                    "status": status,
                    "notes": notes
                }
                
                # In thông tin ra terminal / console bằng JSON
                if len(plate_text) >= 3 and raw_text and raw_text not in ["Lỗi OCR Engine", "Lỗi OCR"]:
                    import json
                    print("\n[KẾT QUẢ NHẬN DIỆN]")
                    print(json.dumps(out_dict, ensure_ascii=False, indent=2))

                # Hiển thị bounding box
                color_rect = (0, 255, 0) # Xanh lục
                if status == "invalid": color_rect = (0, 0, 255) # Đỏ lùi lại
                elif status == "suspected": color_rect = (0, 255, 255) # Vàng chờ đợi
                
                cv2.rectangle(frame, (x1, y1), (x2, y2), color_rect, 2)
                
                # Hiện Text chữ trên hình ảnh
                display_text = plate_text if status != "invalid" else "Unknown"
                label = f"{display_text} ({confidence_percent}%)"
                cv2.rectangle(frame, (x1, max(y1 - 35, 0)), (x1 + len(label) * 11, y1), color_rect, -1)
                cv2.putText(frame, label, (x1, max(y1 - 10, 0)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
                
                # Biến ảnh crop thành base64 để hiển thị lên Web
                _, buffer = cv2.imencode('.jpg', plate_crop)
                crop_b64 = base64.b64encode(buffer).decode('utf-8')
                
                detected_info.append({
                    "raw_plate": raw_text,
                    "plate": display_text,
                    "color": plate_color,
                    "confidence": confidence_percent / 100.0, # UI sẽ lấy cái này x100 nữa
                    "time": current_time,
                    "crop_base64": crop_b64,
                    "plate_type": str(ocr_data.get("plate_type", "")),
                    "rule_description": str(ocr_data.get("rule_description", "")),
                    "status": status,
                    "notes": notes
                })

        return frame, detected_info

    def process_image(self, image_path):
        """
        Nhận diện biển số xe từ file ảnh
        """
        frame = cv2.imread(image_path)
        if frame is None:
            print(f"[ERROR] Không thể đọc ảnh từ: {image_path}")
            return

        print(f"[INFO] Bắt đầu xử lý hình ảnh: {image_path}")
        processed_frame, _ = self.detect_and_recognize(frame)
        
        cv2.imshow("ALPR - Image", processed_frame)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    def process_video(self, video_path):
        """
        Nhận diện biển số xe từ video
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            print(f"[ERROR] Không thể mở video: {video_path}")
            return

        print(f"[INFO] Bắt đầu xử lý video: {video_path}")
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            processed_frame, _ = self.detect_and_recognize(frame)

            cv2.imshow("ALPR - Video", processed_frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

        cap.release()
        cv2.destroyAllWindows()

    def process_webcam(self, camera_id=0):
        """
        Nhận diện biển số xe từ Webcam
        """
        cap = cv2.VideoCapture(camera_id)
        if not cap.isOpened():
            print("[ERROR] Không thể mở Webcam")
            return

        print("[INFO] Đang chạy Webcam. Nhấn 'q' để kết thúc.")
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            processed_frame, _ = self.detect_and_recognize(frame)

            cv2.imshow("ALPR - Webcam", processed_frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

        cap.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    # KHỞI TẠO Hệ thống ALPR
    # best.pt là giả định tên file model YOLO bạn đã train trên dataset biền số xe VN/Quốc tế.
    # Nếu chưa có, bạn tải yolov8n.pt test đỡ để quét xe (nhưng sẽ chỉ quét nguyên chiếc xe thay vì vùng biển).
    alpr = ALPRSystem(yolo_model_path="best.pt", log_file="alpr_result_log.txt")

    print("\n[HỆ THỐNG NHẬN DIỆN BIỂN SỐ XE - ALPR]")
    print("1. Nhận diện từ Hình ảnh")
    print("2. Nhận diện từ Video")
    print("3. Nhận diện từ Webcam")
    
    choice = input("Nhập lựa chọn của bạn (1/2/3): ")

    if choice == '1':
        img_path = input("Nhập đường dẫn file ảnh: ")
        alpr.process_image(img_path)
    elif choice == '2':
        vid_path = input("Nhập đường dẫn file video: ")
        alpr.process_video(vid_path)
    elif choice == '3':
        cam_id = input("Nhập ID camera (mặc định là 0 nếu dùng cam máy tính): ")
        cam_id = int(cam_id) if cam_id.isdigit() else 0
        alpr.process_webcam(cam_id)
    else:
        print("[ERROR] Lựa chọn không hợp lệ!")
