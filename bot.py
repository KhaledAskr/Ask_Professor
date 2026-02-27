import os
import logging
import tempfile
import google.generativeai as genai
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters
from pypdf import PdfReader

# إعداد السجلات
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# المفاتيح من المتغيرات البيئية
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# تخزين مؤقت لمحتوى ملفات المستخدمين
user_documents = {}

def extract_text_from_file(file_path: str) -> str:
    """استخراج النص من ملف PDF أو TXT"""
    try:
        if file_path.endswith('.pdf'):
            reader = PdfReader(file_path)
            text = "\n".join(
                page.extract_text() or "" 
                for page in reader.pages
            )
            return text
        elif file_path.endswith('.txt'):
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        return ""
    except Exception as e:
        logger.error(f"Error extracting text: {e}")
        return ""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """رسالة الترحيب"""
    await update.message.reply_text(
        "🤖 أهلاً بك في **أسأل ذكي**!\n\n"
        "📎 أرسل لي ملف (PDF أو TXT) وسأقوم بقراءته.\n"
        "❓ ثم اسألني عن أي معلومة وسأجيبك منه مباشرة.\n\n"
        "✨ مجاني 100% - مدعوم بـ Google Gemini"
    )

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الملفات المرسلة"""
    user_id = update.message.chat_id
    await update.message.reply_text("⏳ جاري قراءة الملف وتحليله... يرجى الانتظار")
    
    try:
        # تحميل الملف من تليجرام
        file = await context.bot.get_file(update.message.document.file_id)
        file_name = update.message.document.file_name
        local_path = os.path.join(tempfile.gettempdir(), f"{user_id}_{file_name}")
        
        await file.download_to_drive(local_path)
        
        # استخراج النص
        text = extract_text_from_file(local_path)
        
        # تنظيف الملف المؤقت
        if os.path.exists(local_path):
            os.remove(local_path)
        
        if text and len(text.strip()) > 100:
            # تخزين أول 25000 حرف (كافي لمعظم الأسئلة)
            user_documents[user_id] = text[:25000]
            await update.message.reply_text(
                "✅ تم تحليل الملف بنجاح!\n"
                f"📄 عدد الأحرف: {len(text)}\n\n"
                "الآن يمكنك سؤالي عن أي معلومة وردت فيه 🚀"
            )
        else:
            await update.message.reply_text(
                "❌ لم أستطع استخراج نص من الملف.\n"
                "تأكد أنه ملف PDF نصي (ليس صورة) أو جرب ملف TXT."
            )
            
    except Exception as e:
        logger.error(f"Error handling document: {e}")
        await update.message.reply_text(f"❌ حدث خطأ: {str(e)}")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الأسئلة النصية"""
    user_id = update.message.chat_id
    question = update.message.text
    
    # التحقق من وجود ملف مسبقاً
    if user_id not in user_documents:
        await update.message.reply_text(
            "📎 لم أجد أي ملف مرفق!\n"
            "أرسل ملف PDF أو TXT أولاً، ثم اسألني عنه."
        )
        return
    
    await update.message.reply_text("🔍 جاري البحث في الملف والإجابة...")
    
    try:
        # تهيئة Gemini
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel('gemini-1.5-flash')
        
        # بناء البرومبت
        document_text = user_documents[user_id]
        
        prompt = f"""أنت مساعد ذكي متخصص名叫 "أسأل ذكي".

مهمتك: الإجابة على سؤال المستخدم بناءً **فقط** على النص التالي من الملف المرفق.

📄 النص من الملف:
---
{document_text}
---

❓ سؤال المستخدم: {question}

📝 تعليمات الإجابة:
1. أجب باللغة العربية الفصحى.
2. كن مختصراً ودقيقاً.
3. إذا لم تجد الإجابة في النص، قل بوضوح: "عذراً، لا توجد معلومات حول هذا السؤال في الملف المرفق".
4. لا تختلق معلومات من خارج النص.

🤖 إجابتك:"""

        # توليد الإجابة
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1,  # إجابات أكثر دقة وثباتاً
                max_output_tokens=2048
            )
        )
        
        answer = response.text
        
        # إرسال الإجابة (مع تقسيمها إذا كانت طويلة)
        if len(answer) > 4000:
            for i in range(0, len(answer), 4000):
                await update.message.reply_text(answer[i:i+4000])
        else:
            await update.message.reply_text(answer)
            
    except Exception as e:
        logger.error(f"Error generating response: {e}")
        await update.message.reply_text(f"❌ حدث خطأ أثناء الإجابة: {str(e)}")

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الأخطاء العامة"""
    logger.error(f"Update {update} caused error: {context.error}")

# --- نقطة الدخول الرئيسية ---
if __name__ == '__main__':
    # التحقق من المفاتيح
    if not TELEGRAM_TOKEN or not GEMINI_API_KEY:
        logger.error("❌ Missing environment variables: TELEGRAM_TOKEN or GEMINI_API_KEY")
        print("⚠️ تأكد من إضافة TELEGRAM_TOKEN و GEMINI_API_KEY في Secrets")
    else:
        logger.info("✅ Starting Ask Thaki Bot...")
        print("🤖 بوت 'أسأل ذكي' يعمل الآن!")
        
        # بناء التطبيق
        application = (
            ApplicationBuilder()
            .token(TELEGRAM_TOKEN)
            .get_updates_request_kwargs({'timeout': 30})  # زيادة مهلة الاتصال
            .build()
        )
        
        # تسجيل المعالجات
        application.add_handler(CommandHandler('start', start))
        application.add_handler(
            MessageHandler(
                filters.Document.PDF | filters.Document.TXT, 
                handle_document
            )
        )
        application.add_handler(
            MessageHandler(
                filters.TEXT & (~filters.COMMAND), 
                handle_message
            )
        )
        application.add_error_handler(error_handler)
        
        # تشغيل البوت
        application.run_polling(allowed_updates=Update.ALL_TYPES)