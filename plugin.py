import asyncio
import random
import json
import re
import time
import os
import glob
from typing import List, Tuple, Type, Dict, Any, Union, Optional
from urllib.parse import unquote, urljoin
from pathlib import Path
import aiohttp
import toml
import base64

from src.plugin_system import (
    BasePlugin,
    register_plugin,
    BaseCommand,
    ComponentInfo,
    ConfigField,
)
from src.chat.message_receive.message import MessageRecv
from src.plugin_system.apis import send_api
from src.common.logger import get_logger

logger = get_logger("setu_plugin")


# ===== 数据持久化 =====
DATA_DIR = Path(__file__).parent

async def get_img_from_api(api_url: str, plugin_instance: 'SetuPlugin' = None) -> Tuple[bool, Union[str, bytes], str]:
    """
    向API发起请求，获取返回的图片url或数据
    返回: (是否成功, 图片地址/数据, 调试信息)
    """
    # 检查是否为本地图库标记
    if api_url.startswith("本地图库"):
        if plugin_instance is None:
            return False, "", "本地图库需要插件实例支持"
        filename = api_url[4:]
        if filename in plugin_instance.local_img_urls:
            url_list = plugin_instance.local_img_urls[filename]
            if url_list:
                return True, random.choice(url_list), ""
            else:
                return False, "", f"本地图库文件 {filename} 为空。"
        else:
            return False, "", f"本地图库 {filename} 未加载或不存在。"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
    }
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(
                api_url,
                allow_redirects=False,
                ssl=False,
                timeout=aiohttp.ClientTimeout(total=120),
            ) as resp:
                if resp.status >= 400:
                    logger.warning(f"API request to {api_url} failed with status code: {resp.status}")
                    return False, "", f"API响应异常，状态码: {resp.status}"
                
                if 300 <= resp.status < 400:
                    location = resp.headers.get("location", "")
                    if not location.startswith("http"):
                        location = urljoin(api_url, location)
                    return True, unquote(location), ""

                if "image" in resp.headers.get("Content-Type", ""):
                    return True, await resp.read(), ""

                # 尝试从JSON响应中提取图片链接
                text = await resp.text()
                try:
                    data = json.loads(text)
                    # 尝试常见的图片链接字段
                    for key in ["url", "img", "image", "data", "pic"]:
                        if isinstance(data.get(key), str) and data[key].startswith("http"):
                            return True, unquote(data[key]), ""
                    # 尝试在多层结构中查找
                    if isinstance(data.get("data"), list) and len(data["data"]) > 0:
                        first_item = data["data"][0]
                        if isinstance(first_item, dict):
                            for key in ["url", "urls"]:
                                if isinstance(first_item.get(key), dict) and isinstance(first_item[key].get("original"), str):
                                    return True, unquote(first_item[key]["original"]), ""
                                if isinstance(first_item.get(key), str) and first_item[key].startswith("http"):
                                    return True, unquote(first_item[key]), ""
                except (json.JSONDecodeError, TypeError):
                    pass # 不是合法的JSON，继续尝试正则

                # 正则表达式作为最后的尝试
                match = re.search(r'(https?://[^\s"\']+\.(?:jpg|jpeg|png|gif))', text)
                if match:
                    return True, unquote(match.group(1)), ""

                logger.warning(f"Could not find image URL in API response from {api_url}. Response: {text[:200]}")
                return False, "", f"无法从API响应中找到图片链接: {text[:200]}"

    except Exception as e:
        logger.error(f"Error requesting API {api_url}: {e}", exc_info=True)
        return False, "", f"请求API时出错: {e}"


async def send_img_to_stream(stream_id: str, img: Union[str, bytes], api_url: str) -> bool:
    """发送图片到指定的聊天流，返回是否成功"""
    try:
        img_to_send = None
        if isinstance(img, str): # 如果是URL，先下载
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"}
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.get(img, ssl=False, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                    if resp.status == 200:
                        img_bytes = await resp.read()
                        img_to_send = base64.b64encode(img_bytes).decode('utf-8')
                    else:
                        logger.warning(f"Failed to download image from {img} (API: {api_url}), status: {resp.status}")
                        await send_api.text_to_stream(f"图片下载失败，状态码: {resp.status}\nAPI: {api_url}\n图片URL: {img}", stream_id)
                        return False
        else: # 如果是字节数据，直接编码
            img_to_send = base64.b64encode(img).decode('utf-8')

        if img_to_send:
            send_success = await send_api.image_to_stream(img_to_send, stream_id)
            return send_success
        return False

    except Exception as e:
        # 在记录日志和发送消息时，明确指出是哪个图片URL出了问题
        img_url_info = f"\n图片URL: {img}" if isinstance(img, str) else ""
        logger.error(f"Failed to send image (API: {api_url}, ImageURL: {img if isinstance(img, str) else 'N/A'}): {e}", exc_info=True)
        await send_api.text_to_stream(f"图片发送失败: {e}\nAPI: {api_url}{img_url_info}", stream_id)
        return False


# ===== 命令组件 =====

class SetuCommand(BaseCommand):
    """处理'图图'命令"""
    command_name = "setu"
    command_description = "获取一张图片，可指定数量和图库。"
    command_pattern = r"^图图(?!插件)\s*(?P<num>\d*)\s*(?P<gallery>\S*)$"
    command_help = "使用方法: 图图 [数量] [图库名]\n例如: 图图, 图图 5, 图图 二次元"
    command_examples = ["图图", "图图 5", "图图 二次元"]

    async def execute(self) -> Tuple[bool, str, bool]:
        logger.info(f"Executing SetuCommand with message: {self.message.processed_plain_text}")
        # 1. 解析参数
        num_str = self.matched_groups.get("num", "")
        gallery_name = self.matched_groups.get("gallery", "")
        
        max_num = self.get_config("rules.max_num", 10)
        try:
            img_num = int(num_str) if num_str else 1
            if img_num > max_num:
                await self.send_text(f"一次最多只能要 {max_num} 张哦~")
                return True, "请求数量过多", False
        except ValueError:
            img_num = 1

        # 2. 权限和冷却检查
        user_id = self.message.message_info.user_info.user_id
        admins = self.get_config("admins.admins", [])
        is_admin = user_id in admins

        # 3. 群聊检查
        is_group = bool(self.message.message_info.group_info and self.message.message_info.group_info.group_id)
        if is_group:
            enabled_groups_conf = self.get_config("rules.enabled_groups", [])
            # 将配置中的群号转换为字符串以进行正确的比较
            enabled_groups = [str(g) for g in enabled_groups_conf]
            current_group_id = str(self.message.message_info.group_info.group_id)
            
            # 如果 enabled_groups (群白名单) 不为空，则检查当前群是否在里面
            if enabled_groups and current_group_id not in enabled_groups:
                return False, "群聊未启用", True # 不响应，但允许其他插件处理

        # 4. 图库选择
        data = self.plugin._load_data()
        
        # 从 data.json 加载用户添加的在线图库
        online_galleries = data.get("galleries", {})
        
        # 从 data.json 加载本地图库
        local_galleries = data.get("local_galleries", {})

        # 合并所有图库
        all_galleries = {**online_galleries, **local_galleries}

        if not all_galleries:
            await self.send_text("还没有配置任何图库API呢~")
            return True, "无可用图库", False

        target_gallery_name = gallery_name
        fix_gallery = bool(target_gallery_name)

        if target_gallery_name and target_gallery_name not in all_galleries:
            available_galleries = "\n".join(all_galleries.keys())
            await self.send_text(f"不存在图库【{target_gallery_name}】\n可用图库如下：\n{available_galleries}")
            return True, "图库不存在", False

        # 5. 获取图片
        danger_galleries = self.get_config("rules.danger_galleries", [])

        # 如果指定了图库，提前检查是否为危险图库
        if fix_gallery and is_group and target_gallery_name in danger_galleries:
            await self.send_text(f"【{target_gallery_name}】是危险图库，在群聊中不可用哦。")
            return True, "指定了危险图库", False

        await self.send_text("图片下载中，请稍候...")
        
        for i in range(img_num):
            # 如果未指定图库，则随机选择一个
            if not fix_gallery:
                available_keys = [g for g in all_galleries.keys() if not (is_group and g in danger_galleries)]
                if not available_keys:
                    await self.send_text("当前场景没有可用的图库。")
                    return True, "无可用图库", False
                target_gallery_name = random.choice(available_keys)

            # 检查选定的图库是否危险
            if is_group and target_gallery_name in danger_galleries:
                await self.send_text(f"【{target_gallery_name}】是危险图库，在群聊中不可用哦。")
                continue

            api_list = all_galleries.get(target_gallery_name, [])
            if not api_list:
                await self.send_text(f"图库【{target_gallery_name}】是空的，里面没有API。")
                continue
            
            api_url = random.choice(api_list)

            success, img_data, debug_info = await get_img_from_api(api_url, self.plugin)

            if success:
                send_success = await send_img_to_stream(self.message.chat_stream.stream_id, img_data, api_url)
                if not send_success:
                    await self.send_text(f"图片从【{target_gallery_name}】获取成功，但发送失败了。")
            else:
                await self.send_text(f"从【{target_gallery_name}】获取图片失败了QAQ\n原因: {debug_info}")
            
            if img_num > 1:
                await asyncio.sleep(1) # 多张图片之间稍作停顿

        if img_num > 1:
            await self.send_text("图片已全部发送完毕~")

        return True, "图片发送完成", False


# ===== 管理员命令 =====

class SetuHelpCommand(BaseCommand):
    """显示帮助信息"""
    command_name = "setu_help"
    command_description = "显示插件的帮助信息。"
    command_pattern = r"^图图插件帮助$"
    command_help = "使用方法: 图图插件帮助"
    command_examples = ["图图插件帮助"]

    async def execute(self) -> Tuple[bool, str, bool]:
        help_text = """
图图插件帮助:
- 图图 [数量] [图库名] - 获取图片 (例如: 图图, 图图 5, 图图 二次元)
- 图图插件帮助 - 显示此帮助

管理员命令:
- 图图插件群管理 - 查看已启用的群聊白名单
- 图图插件接口管理 - 查看所有图库和API
- 图图插件接口管理 [图库名] + [API链接] - 添加API
- 图图插件接口管理 [图库名] - [API链接] - 删除API
- 图图插件刷新本地图库 - 从本地路径加载图库文件
- 图图插件接口测试 [API链接] - 测试指定API
- 图图插件图片测试 [图片URL] - 测试图片URL
        """
        await self.send_text(help_text.strip())
        return True, "帮助已发送", False

class SetuAdminGroupCommand(BaseCommand):
    """管理启用的群聊"""
    command_name = "setu_admin_group"
    command_description = "查看插件启用的群聊白名单。"
    command_pattern = r"^图图插件群管理$"
    command_help = "使用方法: 图图插件群管理"
    command_examples = ["图图插件群管理"]

    async def execute(self) -> Tuple[bool, str, bool]:
        # 权限检查
        admins = [str(admin_id) for admin_id in self.get_config("admins.admins", [])]
        user_id = str(self.message.message_info.user_info.user_id)

        if user_id not in admins:
            if self.message.message_info.group_info:
                return False, "权限不足 (群聊静默)", True
            else:
                await self.send_text("你没有权限执行此命令哦~")
                return True, "权限不足", False

        enabled_groups = self.get_config("rules.enabled_groups", [])
        group_list_str = "\n".join(map(str, enabled_groups)) if enabled_groups else "无 (所有群聊均可使用)"
        await self.send_text(f"图图插件当前已启用的群聊白名单 (来自config.toml)：\n{group_list_str}")
        return True, "列表已发送", False

class SetuAdminApiCommand(BaseCommand):
    """管理图库和API"""
    command_name = "setu_admin_api"
    command_description = "管理在线图库和API。"
    command_pattern = r"^图图插件接口管理\s*(?P<gallery>\S*)\s*(?P<op>[+\-]?)\s*(?P<api_url>\S*)$"
    command_help = "使用方法: 图图插件接口管理 [图库名] [+|-] [API链接]"
    command_examples = ["图图插件接口管理", "图图插件接口管理 二次元 + https://api.example.com", "图图插件接口管理 二次元 - https://api.example.com"]

    async def execute(self) -> Tuple[bool, str, bool]:
        # 权限检查
        admins = [str(admin_id) for admin_id in self.get_config("admins.admins", [])]
        user_id = str(self.message.message_info.user_info.user_id)

        if user_id not in admins:
            if self.message.message_info.group_info:
                return False, "权限不足 (群聊静默)", True
            else:
                await self.send_text("你没有权限执行此命令哦~")
                return True, "权限不足", False

        gallery_name = self.matched_groups.get("gallery", "")
        op = self.matched_groups.get("op", "")
        api_url = self.matched_groups.get("api_url", "")
        
        data = self.plugin._load_data()
        galleries = data.get("galleries", {})

        if not gallery_name:
            # 显示所有图库信息
            online_galleries = data.get("galleries", {})
            local_info_dict = self.plugin.local_img_urls
            
            online_info = "\n\n".join(
                f"【{name}】(数量: {len(apis)})\n" + "\n".join(f"- {api}" for api in apis)
                for name, apis in online_galleries.items()
            )
            local_info = "\n".join(
                f"- {name} (数量: {len(urls)})"
                for name, urls in local_info_dict.items()
            )

            info_str = (
                f"--- 在线/混合图库 ---\n{online_info if online_info else '无'}\n\n"
                f"--- 已加载的本地图库文件 ---\n{local_info if local_info else '无'}"
            )
            await self.send_text(f"图图插件接口管理:\n{info_str}\n\n提示: 可使用 '图图插件接口管理 [图库名] + 本地图库文件名.txt' 来添加本地图库。")
            return True, "API列表已发送", False

        if not op or not api_url:
            apis = galleries.get(gallery_name, [])
            api_list_str = "\n".join(f"- {api}" for api in apis) if apis else "该图库为空。"
            await self.send_text(f"图库【{gallery_name}】:\n{api_list_str}")
            return True, "图库API列表已发送", False

        if op == "+":
            # 检查是否是添加本地图库
            if api_url.startswith("本地图库"):
                filename = api_url[4:]
                if filename not in self.plugin.local_img_urls:
                    await self.send_text(f"本地图库文件 '{filename}' 未加载。请先确保文件存在于指定目录，然后使用 '图图插件刷新本地图库' 命令。")
                    return True, "本地图库文件未加载", False
            
            if gallery_name not in galleries:
                galleries[gallery_name] = []
            if api_url in galleries[gallery_name]:
                await self.send_text(f"API或标记 '{api_url}' 已存在于图库【{gallery_name}】中。")
            else:
                galleries[gallery_name].append(api_url)
                data["galleries"] = galleries
                self.plugin._save_data(data)
                await self.send_text(f"已将 '{api_url}' 添加到图库【{gallery_name}】。")
        elif op == "-":
            if gallery_name not in galleries or api_url not in galleries[gallery_name]:
                await self.send_text(f"API或标记 '{api_url}' 在图库【{gallery_name}】中未找到。")
            else:
                galleries[gallery_name].remove(api_url)
                if not galleries[gallery_name]:
                    del galleries[gallery_name]
                data["galleries"] = galleries
                self.plugin._save_data(data)
                await self.send_text(f"已从图库【{gallery_name}】中移除 '{api_url}'。")

        return True, "API操作完成", False

class SetuAdminTestApiCommand(BaseCommand):
    """测试API接口"""
    command_name = "setu_admin_test_api"
    command_description = "测试指定的API链接。"
    command_pattern = r"^图图插件接口测试\s+(?P<api_url>\S+)$"
    command_help = "使用方法: 图图插件接口测试 [API链接]"
    command_examples = ["图图插件接口测试 https://api.lolicon.app/setu/v2"]

    async def execute(self) -> Tuple[bool, str, bool]:
        # 权限检查
        admins = [str(admin_id) for admin_id in self.get_config("admins.admins", [])]
        user_id = str(self.message.message_info.user_info.user_id)

        if user_id not in admins:
            if self.message.message_info.group_info:
                return False, "权限不足 (群聊静默)", True
            else:
                await self.send_text("你没有权限执行此命令哦~")
                return True, "权限不足", False

        api_url = self.matched_groups.get("api_url", "")
        if not api_url:
            await self.send_text("请输入需要测试的API链接或本地图库标记 (例如: 本地图库文件名.txt)。")
            return True, "缺少参数", False
        
        await self.send_text(f"正在测试: {api_url}...")
        success, img_data, debug_info = await get_img_from_api(api_url, self.plugin)

        if success:
            await self.send_text("API或本地图库测试成功！尝试发送一张图片...")
            await send_img_to_stream(self.message.chat_stream.stream_id, img_data, api_url)
        else:
            await self.send_text(f"测试失败。\n原因: {debug_info}")
            
        return True, "API测试完成", False

class SetuAdminFlushCommand(BaseCommand):
    """刷新本地图库"""
    command_name = "setu_admin_flush"
    command_description = "刷新本地图库。"
    command_pattern = r"^图图插件刷新本地图库$"
    command_help = "使用方法: 图图插件刷新本地图库"
    command_examples = ["图图插件刷新本地图库"]

    async def execute(self) -> Tuple[bool, str, bool]:
        # 权限检查
        admins = [str(admin_id) for admin_id in self.get_config("admins.admins", [])]
        user_id = str(self.message.message_info.user_info.user_id)

        if user_id not in admins:
            if self.message.message_info.group_info:
                return False, "权限不足 (群聊静默)", True
            else:
                await self.send_text("你没有权限执行此命令哦~")
                return True, "权限不足", False

        flush_result = self.plugin._flush_local_galleries()
        
        if flush_result is not None:
            loaded_galleries = flush_result.get("loaded", {})
            failed_files = flush_result.get("failed", [])
            
            # 构建成功加载的文件信息
            success_info = "\n".join([f"- {name} (数量: {len(urls)})" for name, urls in loaded_galleries.items()])
            
            # 构建响应消息
            message_parts = ["本地图库刷新完成！"]
            
            if success_info:
                message_parts.append(f"\n✅ 成功加载的文件:\n{success_info}")
            else:
                message_parts.append("\n⚠️ 未找到任何可用的本地图库文件。")
            
            if failed_files:
                failed_info = "\n".join([f"- {file}" for file in failed_files])
                message_parts.append(f"\n\n❌ 无法读取的文件:\n{failed_info}")
            
            await self.send_text("".join(message_parts))
        else:
            await self.send_text("本地图库路径配置不正确或无法访问，请检查配置文件。")

        return True, "刷新完成", False

class SetuAdminTestImgCommand(BaseCommand):
    """测试图片链接"""
    command_name = "setu_admin_test_img"
    command_description = "测试指定的图片链接。"
    command_pattern = r"^图图插件图片测试\s+(\S+)$"
    command_help = "使用方法: 图图插件图片测试 [图片URL]"
    command_examples = ["图图插件图片测试 https://i.pixiv.cat/img-original/img/2023/10/29/00/00/07/112984237_p0.png"]

    async def execute(self) -> Tuple[bool, str, bool]:
        # 权限检查
        admins = [str(admin_id) for admin_id in self.get_config("admins.admins", [])]
        user_id = str(self.message.message_info.user_info.user_id)

        if user_id not in admins:
            if self.message.message_info.group_info:
                return False, "权限不足 (群聊静默)", True
            else:
                await self.send_text("你没有权限执行此命令哦~")
                return True, "权限不足", False

        # 修正正则匹配组的获取方式
        match = self.message.processed_plain_text.strip()
        import re
        pattern_match = re.match(self.command_pattern, match)
        img_url = pattern_match.group(1) if pattern_match else ""
        
        if not img_url:
            await self.send_text("请输入需要测试的图片链接。")
            return True, "缺少参数", False
            
        await self.send_text(f"正在测试图片链接: {img_url}...")
        await send_img_to_stream(self.message.chat_stream.stream_id, img_url, "N/A")
        return True, "图片测试完成", False

# ===== 插件注册 =====

@register_plugin
class SetuPlugin(BasePlugin):
    """一个可高度自定义的涩图插件"""

    plugin_name: str = "setu_plugin"
    enable_plugin: bool = True

    config_file_name: str = "config.toml"
    dependencies: List[str] = []
    python_dependencies: List[str] = ["aiohttp"]

    config_section_descriptions: dict = {
        "plugin": "插件基础配置",
        "admins": "管理员设置",
        "rules": "规则设置",
    }
    
    config_schema: dict = {
        "plugin": {
            "enabled": ConfigField(type=bool, default=True, description="是否启用插件"),
            "config_version": ConfigField(type=str, default="1.1.0", description="插件配置文件版本号"),
        },
        "admins": {
            "admins": ConfigField(type=list, default=[], description="管理员QQ号列表(可写多个，使用英文逗号分割)"),
        },
        "rules": {
            "max_num": ConfigField(type=int, default=10, description="一次最多获取的图片数量"),
            "danger_galleries": ConfigField(type=list, default=['三次元'], description="危险图库列表，在群聊中禁用 (例如:danger_galleries = ['三次元', '真人'])"),
            "enabled_groups": ConfigField(type=list, default=[], description="启用插件的群号列表，为空则所有群聊可用(可写多个，使用英文逗号分割)"),
            "local_gallery_path": ConfigField(type=str, default="local_galleries", description="本地图库的路径 (存放文本文件)。支持 .txt、无扩展名等多种文本文件格式。默认为插件目录下的 'local_galleries'，也支持绝对路径。"),
            "data_file_path": ConfigField(type=str, default="data.json", description="数据文件的路径 (用于存储用户添加的API等)。默认为插件目录下的 'data.json'，也支持绝对路径。"),
        }
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.local_img_urls: Dict[str, List[str]] = {}
        # 将 self 实例赋给所有命令类，以便它们可以调用插件的方法
        for _, command_class in self.get_plugin_components():
            command_class.plugin = self
            
        # 插件加载时，确保数据文件和目录存在，并加载本地图库
        self._load_data()
        self._ensure_local_gallery_path_exists()
        flush_result = self._flush_local_galleries() # 启动时加载一次
        
        # 启动时不输出任何成功或失败的统计信息
        # 具体的文件读取错误已在 _flush_local_galleries 中单独记录
        pass

    def _get_data_file_path(self) -> Path:
        """获取数据文件的完整路径"""
        path_str = self.get_config("rules.data_file_path", "data.json")
        path = Path(path_str)
        if not path.is_absolute():
            path = DATA_DIR / path
        return path

    def _load_data(self) -> dict:
        """加载数据文件，如果不存在则创建"""
        data_file = self._get_data_file_path()
        if not data_file.parent.exists():
            data_file.parent.mkdir(parents=True, exist_ok=True)
        
        if not data_file.exists():
            try:
                with open(data_file, "w", encoding="utf-8") as f:
                    # local_galleries 不再需要持久化到 data.json
                    json.dump({"galleries": {}}, f, ensure_ascii=False, indent=4)
                return {"galleries": {}}
            except Exception as e:
                logger.error(f"无法创建数据文件 {data_file}: {e}")
                return {"galleries": {}}
        try:
            with open(data_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                # 兼容旧版数据，移除 local_galleries
                if "local_galleries" in data:
                    del data["local_galleries"]
                    self._save_data(data)
                return data
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"Failed to load data from {data_file}: {e}")
            return {"galleries": {}}

    def _save_data(self, data: dict):
        """保存数据到文件"""
        data_file = self._get_data_file_path()
        try:
            with open(data_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except IOError as e:
            logger.error(f"Failed to save data to {data_file}: {e}")

    def _ensure_local_gallery_path_exists(self):
        """确保本地图库路径存在，如果不存在则创建。"""
        try:
            local_path_str = self.get_config("rules.local_gallery_path", "local_galleries")
            local_path = Path(local_path_str)
            if not local_path.is_absolute():
                local_path = DATA_DIR / local_path
            
            if not local_path.is_dir():
                try:
                    local_path.mkdir(parents=True, exist_ok=True)
                except Exception as e:
                    logger.error(f"无法创建本地图库目录 '{local_path}': {e}")
        except Exception as e:
            logger.error(f"本地图库路径配置错误: {e}", exc_info=True)

    def _is_text_file(self, file_path: Path) -> bool:
        """
        检查文件是否为文本文件，支持跨平台兼容性
        """
        # 1. 检查常见的文本文件扩展名
        text_extensions = {'.txt', '.text', '.list', '.urls', '.conf', '.cfg', '.ini', '.log'}
        if file_path.suffix.lower() in text_extensions:
            return True
        
        # 2. 对于无扩展名的文件，尝试读取前几个字节判断是否为文本
        if not file_path.suffix:
            try:
                with open(file_path, 'rb') as f:
                    # 读取前1024字节
                    sample = f.read(1024)
                    if not sample:
                        return False
                    
                    # 检查是否包含null字节（二进制文件的特征）
                    if b'\x00' in sample:
                        return False
                    
                    # 尝试解码为文本
                    try:
                        sample.decode('utf-8')
                        return True
                    except UnicodeDecodeError:
                        try:
                            sample.decode('gbk')
                            return True
                        except UnicodeDecodeError:
                            return False
            except Exception:
                return False
        
        # 3. 其他扩展名的文件，尝试简单的文本检测
        try:
            with open(file_path, 'rb') as f:
                sample = f.read(512)
                if not sample:
                    return False
                
                # 检查是否包含过多的null字节
                null_ratio = sample.count(b'\x00') / len(sample)
                if null_ratio > 0.1:  # 如果null字节超过10%，认为是二进制文件
                    return False
                
                # 尝试解码
                try:
                    sample.decode('utf-8')
                    return True
                except UnicodeDecodeError:
                    try:
                        sample.decode('gbk')
                        return True
                    except UnicodeDecodeError:
                        return False
        except Exception:
            return False

    def _flush_local_galleries(self) -> Optional[Dict[str, List[str]]]:
        """
        从本地路径加载所有文本图库文件到内存中。
        支持多种文件扩展名和无扩展名文件，具备跨平台兼容性。
        返回加载的图库字典，如果路径无效则返回 None。
        返回格式: {"loaded": {filename: [urls]}, "failed": [failed_filenames]}
        """
        try:
            local_path_str = self.get_config("rules.local_gallery_path", "local_galleries")
            local_path = Path(local_path_str)
            if not local_path.is_absolute():
                local_path = DATA_DIR / local_path
            
            if not local_path.is_dir():
                logger.warning(f"Local gallery path '{local_path}' is not a valid directory.")
                return None

            loaded_galleries = {}
            failed_files = []
            
            # 获取目录下的所有文件
            try:
                all_files = [f for f in local_path.iterdir() if f.is_file()]
            except Exception as e:
                logger.error(f"Failed to list files in {local_path}: {e}")
                return None
            
            # 过滤出文本文件
            text_files = [f for f in all_files if self._is_text_file(f)]
            
            
            for file_path in text_files:
                filename = file_path.name  # 使用完整文件名作为 key
                encodings = ['utf-8', 'gbk', 'gb2312', 'big5', 'latin-1']
                lines = []
                read_success = False
                
                for encoding in encodings:
                    try:
                        with open(file_path, "r", encoding=encoding) as f:
                            lines = [line.strip() for line in f if line.strip() and line.strip().startswith("http")]
                        
                        read_success = True
                        break
                    except UnicodeDecodeError:
                        continue
                    except Exception as e:
                        logger.warning(f"Error reading {file_path} with {encoding}: {e}")
                        continue
                
                if read_success and lines:
                    loaded_galleries[filename] = lines
                    
                elif read_success and not lines:
                    logger.warning(f"文件 {filename} 读取成功但不包含有效的URL链接（必须以http/https开头）")
                    failed_files.append(f"{filename} (无有效URL)")
                else:
                    # 所有编码都失败了
                    logger.warning(f"文件 {filename} 使用所有支持的编码格式都无法读取: {', '.join(encodings)}")
                    failed_files.append(f"{filename} (编码不支持)")
            
            self.local_img_urls = loaded_galleries
            
            
            
            # 返回包含成功和失败信息的字典
            return {
                "loaded": loaded_galleries,
                "failed": failed_files
            }
        except Exception as e:
            logger.error(f"Error flushing local galleries: {e}", exc_info=True)
            return None

    def get_plugin_components(self) -> List[Tuple[ComponentInfo, Type]]:
        if not self.get_config("plugin.enabled", True):
            return []
            
        return [
            (SetuCommand.get_command_info(), SetuCommand),
            (SetuHelpCommand.get_command_info(), SetuHelpCommand),
            (SetuAdminGroupCommand.get_command_info(), SetuAdminGroupCommand),
            (SetuAdminApiCommand.get_command_info(), SetuAdminApiCommand),
            (SetuAdminTestApiCommand.get_command_info(), SetuAdminTestApiCommand),
            (SetuAdminFlushCommand.get_command_info(), SetuAdminFlushCommand),
            (SetuAdminTestImgCommand.get_command_info(), SetuAdminTestImgCommand),
        ]