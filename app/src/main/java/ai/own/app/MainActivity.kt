package ai.own.app

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.net.Uri
import android.view.Gravity
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    private lateinit var transcript: TextView
    private lateinit var input: EditText
    private var modelPath: String? = null

    private val pickModel = 1001

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        buildScreen()
    }

    private fun buildScreen() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 28, 24, 20)
        }
        val heading = TextView(this).apply {
            text = "own.ai"
            textSize = 30f
        }
        val status = TextView(this).apply {
            text = "Private, on-device AI · Offline"
            textSize = 14f
        }
        val choose = Button(this).apply {
            text = "Choose Qwen GGUF model"
            setOnClickListener {
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }
                startActivityForResult(intent, pickModel)
            }
        }
        transcript = TextView(this).apply {
            text = "Welcome to own.ai.\n\nChoose your Qwen3-4B GGUF model to get started.\n\nThe model stays on your device."
            textSize = 16f
            setPadding(8, 18, 8, 18)
        }
        val scroll = ScrollView(this).apply { addView(transcript) }
        input = EditText(this).apply {
            hint = "Message own.ai"
            minLines = 1
            maxLines = 4
        }
        val send = Button(this).apply {
            text = "Send"
            setOnClickListener { sendMessage() }
        }

        root.addView(heading)
        root.addView(status)
        root.addView(choose)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(input)
        root.addView(send)
        setContentView(root)
    }

    @Deprecated("Deprecated in Android")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == pickModel && resultCode == RESULT_OK) {
            val uri: Uri = data?.data ?: return
            contentResolver.takePersistableUriPermission(
                uri, Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
            modelPath = uri.toString()
            transcript.text = "Model selected:\n$uri\n\nThis starter build can select a GGUF file. Native Qwen inference is the next integration step."
        }
    }

    private fun sendMessage() {
        val message = input.text.toString().trim()
        if (message.isEmpty()) return
        if (modelPath == null) {
            Toast.makeText(this, "Choose a GGUF model first.", Toast.LENGTH_SHORT).show()
            return
        }
        transcript.append("\n\nYou: $message\n\nown.ai: The Android build scaffold is ready, but the llama.cpp inference engine has not yet been connected.")
        input.text.clear()
    }
}
