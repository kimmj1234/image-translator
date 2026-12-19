package io.github.kimmj1234.imagetranslator;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Rect;
import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions;
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions;
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;
import org.json.JSONArray;
import org.json.JSONObject;

/** 파이썬에서 부른다. PNG 를 받아 줄마다 [글자, 왼쪽, 위, 오른쪽, 아래] 를 JSON 으로 돌려준다. */
public class Ocr {
    public static String read(byte[] png, String source) throws Exception {
        Bitmap bitmap = BitmapFactory.decodeByteArray(png, 0, png.length);
        TextRecognizer recognizer = TextRecognition.getClient(
            source.equals("ja") ? new JapaneseTextRecognizerOptions.Builder().build()
            : source.startsWith("zh") ? new ChineseTextRecognizerOptions.Builder().build()
            : source.equals("ko") ? new KoreanTextRecognizerOptions.Builder().build()
            : TextRecognizerOptions.DEFAULT_OPTIONS);
        try {
            Text text = Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap, 0)));
            JSONArray lines = new JSONArray();
            for (Text.TextBlock block : text.getTextBlocks())
                for (Text.Line line : block.getLines()) {
                    Rect r = line.getBoundingBox();
                    if (r != null)
                        lines.put(new JSONArray().put(line.getText()).put(r.left).put(r.top).put(r.right).put(r.bottom));
                }
            return lines.toString();
        } finally {
            recognizer.close();
        }
    }
}
