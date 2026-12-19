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
    /** ML Kit 은 멀리 떨어진 글자(배지와 옆의 가격)도 한 줄로 묶는다. 넓게 벌어진 곳에서 나눈다. */
    private static void split(Text.Line line, JSONArray out) throws Exception {
        String text = line.getText();
        Rect part = null;
        int start = 0, end = 0;
        for (Text.Element element : line.getElements())
            for (Text.Symbol symbol : element.getSymbols()) {
                Rect r = symbol.getBoundingBox();
                int at = text.indexOf(symbol.getText(), end);
                if (r == null || at < 0) continue;
                if (part != null && r.left - part.right > line.getBoundingBox().height() * 0.8) {
                    add(out, text.substring(start, end), part);
                    part = null;
                }
                if (part == null) {
                    part = new Rect(r);
                    start = at;
                } else {
                    part.union(r);
                }
                end = at + symbol.getText().length();
            }
        if (part != null) add(out, text.substring(start, end), part);
        else if (line.getBoundingBox() != null) add(out, text, line.getBoundingBox());
    }

    private static void add(JSONArray out, String text, Rect r) {
        out.put(new JSONArray().put(text.trim()).put(r.left).put(r.top).put(r.right).put(r.bottom));
    }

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
                for (Text.Line line : block.getLines())
                    split(line, lines);
            return lines.toString();
        } finally {
            recognizer.close();
        }
    }
}
