import os
import requests
import json
import re
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import datetime
import random

# ================= 1. 配置区 =================

LLM_PROVIDER = "deepseek"
DEEPSEEK_API_KEY = "sk-457b5e3f2d634977ae725b5605aa27f4"

FONT_FILE = "font.ttf"
LOGO_FILE = "logo.png"

XIAOHONGSHU_NICKNAME = "涨知识"

OUTPUT_FOLDER = f"posts_for_{XIAOHONGSHU_NICKNAME}_{datetime.datetime.now().strftime("%Y-%m-%d-%H-%M-%S")}"
XHS_WIDTH = 1080
XHS_HEIGHT = 1440

SYSTEM_PROMPT = """
你现在是一个小红书国学爆款博主,每日分享生僻词。请帮我生成 5 个由两个极其冷门、极具挑战性的生僻字组成的冷门词汇。
要求：
1. 必须以严格的 JSON 格式输出，最外层包含一个数组键 "combinations"。
2. 不要包含任何额外的解释、寒暄或 Markdown 标记。
3. JSON 数组中的每个对象必须包含以下 5 个 key：
   - "combination_words": 两个生僻字的词汇（例如："烎靐"）
   - "keep_pinyin": 整个组合的完整拼音（例如："yín bèng"）
   - "target_word_index": 你决定在图片上只标拼音和意思的字的索引 (从0开始，例如：1 表示只标靐)
   - "brief_meaning": 这整个组合或那个 target_word 的简洁意思（20字以内，要有悬念，例如："形容斗志昂扬、热血沸腾的样子"）
   - "xiaohongshu_hook": 适合发小红书的吸睛爆款标题/互动文案（例如："图3这个字我不百度真不认识，求学霸科普！😵"）
"""


# ================= 2. 功能模块 =================

def ensure_resources():
    if not os.path.exists(FONT_FILE):
        print(f"❌ 错误: 找不到字体文件 {FONT_FILE}")
        exit()
    if not os.path.exists(LOGO_FILE):
        print(f"❌ 错误: 找不到小图标文件 {LOGO_FILE}。请提供一个PNG格式的logo。")
        exit()
    if not os.path.exists(OUTPUT_FOLDER):
        os.makedirs(OUTPUT_FOLDER)


def generate_textured_bg(width, height):
    base_color = (245, 243, 235)
    img = Image.new("RGB", (width, height), base_color)
    draw = ImageDraw.Draw(img)

    for _ in range(3000):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)

        r = max(0, min(255, base_color[0] + random.randint(-5, 5)))
        g = max(0, min(255, base_color[1] + random.randint(-5, 5)))
        b = max(0, min(255, base_color[2] + random.randint(-5, 5)))

        draw.point((x, y), fill=(r, g, b))

    img = img.filter(ImageFilter.GaussianBlur(radius=1))
    return img


def fetch_combinations_from_llm():
    url = "https://api.deepseek.com/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    }
    data = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT}
        ],
        "temperature": 0.7,
        "response_format": {"type": "json_object"}
    }

    try:
        response = requests.post(url, headers=headers, json=data)
        response.raise_for_status()
        result = response.json()
        raw_text = result['choices'][0]['message']['content']

        cleaned_text = re.sub(r'^```json\s*', '', raw_text, flags=re.IGNORECASE)
        cleaned_text = re.sub(r'\s*```$', '', cleaned_text)

        parsed_json = json.loads(cleaned_text)

        if isinstance(parsed_json, dict):
            return parsed_json.get("combinations", [])
        else:
            print("❌ 数据类型错误。")
            return []

    except requests.exceptions.RequestException as e:
        print(f"❌ 网络请求失败: {e}")
        return []
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}\n大模型返回:\n{raw_text}")
        return []
    except Exception as e:
        print(f"❌ 未知错误: {e}")
        return []


def generate_combination_image(data):
    words_str = data.get("combination_words", "")
    target_index = data.get("target_word_index", 0)

    # 防止索引越界
    if target_index >= len(words_str) or target_index < 0:
        target_index = 0

    full_pinyin_str = data.get("keep_pinyin", "")
    pinyin_list = full_pinyin_str.split(" ")

    # 拼音与字数不匹配兜底
    if len(pinyin_list) != len(words_str):
        pinyin_list = [full_pinyin_str] * len(words_str)

    meaning = data.get("brief_meaning", "")

    img = generate_textured_bg(XHS_WIDTH, XHS_HEIGHT)
    draw = ImageDraw.Draw(img)

    try:
        # 调整了拼音大小，放在字正上方时稍微小一点更精致
        font_pinyin = ImageFont.truetype(FONT_FILE, 85)
        font_main = ImageFont.truetype(FONT_FILE, 350)
        font_meaning = ImageFont.truetype(FONT_FILE, 70)
    except Exception as e:
        print(f"❌ 字体加载失败: {e}")
        return

    # 1. 粘贴 Logo (已修复透明底白框问题)
    try:
        logo = Image.open(LOGO_FILE).convert("RGBA")
        logo_w, logo_h = logo.size
        if logo_w > 150:
            scale_factor = 150 / logo_w
            logo = logo.resize((int(logo_w * scale_factor), int(logo_h * scale_factor)), Image.Resampling.LANCZOS)
        # 注意这里加上了 mask=logo，利用自身的 Alpha 通道去底
        img.paste(logo, (50, 50), mask=logo)
    except Exception as e:
        print(f"❌ 粘贴logo失败: {e}")

    # 2. 核心排版调整：整体上移，拼音精准对齐
    chars = [c for c in words_str]
    char_size = 350
    main_char_spacing = 40  # 字间距

    total_chars_w = len(chars) * char_size + (len(chars) - 1) * main_char_spacing
    x_start = (XHS_WIDTH - total_chars_w) / 2

    # 整体视觉重心上移 (从0.35上移到0.28)
    y_main = XHS_HEIGHT * 0.28

    for i, char in enumerate(chars):
        # 当前字所在的 X 坐标
        current_x = x_start + i * (char_size + main_char_spacing)

        # 如果是我们要科普的那个目标字，在它正上方画拼音
        if i == target_index:
            target_pinyin = pinyin_list[target_index]

            # 计算拼音的宽高
            bbox_pinyin = draw.textbbox((0, 0), target_pinyin, font=font_pinyin)
            pinyin_w = bbox_pinyin[2] - bbox_pinyin[0]
            pinyin_h = bbox_pinyin[3] - bbox_pinyin[1]

            # 拼音中心点对齐生僻字的中心点
            pinyin_x = current_x + (char_size / 2) - (pinyin_w / 2)
            # 拼音放在字的上方 (减去拼音高度和间距)
            pinyin_y = y_main - pinyin_h - 40

            # 拼音用暗红色高亮，更抓眼球
            draw.text((pinyin_x, pinyin_y), target_pinyin, font=font_pinyin, fill=(150, 40, 40))

        # 绘制主字
        draw.text((current_x, y_main), char, font=font_main, fill=(30, 30, 30))

    # 3. 绘制释义（紧跟在主字下方，排版更紧凑）
    y_meaning = y_main + char_size + 120
    max_text_width = XHS_WIDTH * 0.8
    lines = []
    current_line = ""

    for char in meaning:
        test_line = current_line + char
        # 使用精确的宽度计算
        bbox_test = draw.textbbox((0, 0), test_line, font=font_meaning)
        test_w = bbox_test[2] - bbox_test[0]
        if test_w <= max_text_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = char
    lines.append(current_line)

    for line in lines:
        bbox_line = draw.textbbox((0, 0), line, font=font_meaning)
        line_w = bbox_line[2] - bbox_line[0]
        line_h = bbox_line[3] - bbox_line[1]
        draw.text(((XHS_WIDTH - line_w) / 2, y_meaning), line, font=font_meaning, fill=(100, 100, 100))
        y_meaning += line_h + 30  # 行距

    # 4. 保存
    save_path = os.path.join(OUTPUT_FOLDER, f"{words_str}.jpg")
    img.save(save_path, quality=95)
    print(f"✅ 爆款图片已生成: {save_path}")


# ================= 3. 主程序 =================

if __name__ == "__main__":
    print("🚀 爆款生僻字“流量制造机”启动...")
    ensure_resources()

    print("\n正在向 DeepSeek 请求今日份爆款文案...")
    combination_list = fetch_combinations_from_llm()

    if combination_list:
        print(f"✅ 成功获取 {len(combination_list)} 个组合。开始批量制造爆款图...\n")

        for index, item in enumerate(combination_list):
            generate_combination_image(item)
            print(f"--- [图片 {index + 1} 配套小红书互动文案] ---")
            print(f"{item['xiaohongshu_hook']}\n")

        print(f"🎉 任务完成！请移步文件夹发布笔记: {OUTPUT_FOLDER}")
    else:
        print("❌ 未能获取到有效的生僻字数据。")