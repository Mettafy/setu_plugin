# 涩图插件 (Setu Plugin)

- 这是一个为 MaiBot 设计的功能插件，它提供了图片获取功能，支持在线API图库和本地图库管理，移植自 nonebot_plugin_setu_customization。

- 原作者项目 ：https://github.com/nikissXI/nonebot_plugins
- MaiBot项目：https://github.com/MaiM-with-u



> [!NOTE]
>
> **免责声明**
> 本插件全部代码由 **Claude大型语言模型（LLM）** 进行编写和优化。作者不对因使用本插件或其获取内容所导致的任何直接或间接的问题、损失或纠纷承担任何责任。**请用户自行评估风险并谨慎使用**。



## ⚠️ 注意事项

在使用本插件前，请务必阅读并理解以下几点，以确保插件能够顺利运行：

1. **`config.toml`配置文件**：
   - 插件首次运行时会自动生成配置文件，**请勿手动创建**。
   - 配置文件生成后，您可以根据需要修改其中的设置。

2. **管理员权限**
   您**必须**在 `config.toml` 的 `[admins]` -> `admins` 列表中添加您的QQ号，才能使用管理员命令。

3. **群聊白名单**
   如果您希望在特定群聊中使用插件，请在 `[rules]` -> `enabled_groups` 中添加群号。留空则所有群聊均可使用。

4. **危险图库限制**
   在 `[rules]` -> `danger_galleries` 中配置的图库将在群聊中被禁用，仅在私聊中可用。

5. **本地图库文件格式**
   - 支持多种文本文件格式：`.txt`、`.text`、`.list`、`.urls`、`.conf`、`.cfg`、`.ini`、`.log` 以及无扩展名文件
   - 支持多种编码格式：UTF-8、GBK、GB2312、Big5、Latin-1
   - 每行一个图片URL（HTTP/HTTPS链接），不是本地图片路径
   - 本地图库需要通过管理命令关联到在线图库才能使用
   - 跨平台兼容：Windows、Linux、macOS 均可正常使用






## 🚀 如何使用

0. 将 `setu_plugin` 文件夹放入 MaiBot 的 `plugins` 目录下。

1. **启用插件**: 确保 `config.toml` 中的 `[plugin]` -> `enabled` 设置为 `true`。
2. **配置管理员**: 在 `[admins]` -> `admins` 列表中填入您的QQ号。
3. **配置群聊白名单**（可选）: 在 `[rules]` -> `enabled_groups` 中添加允许使用的群号。
4. **添加图库**: 使用管理员命令添加在线图库API或配置本地图库。
5. **重启 MaiBot**: 保存您的配置并重启Bot。



## ⚙️ 配置详解 (`config.toml`)

插件的配置文件分为三个主要部分：`plugin`（基础设置）、`admins`（管理员设置）和 `rules`（规则设置）。

### 配置示例

```toml
# [plugin] 插件基础配置
[plugin]
# 是否启用插件
enabled = true
# 插件配置文件版本号
config_version = "1.1.0"

# [admins] 管理员设置
[admins]
# 管理员QQ号列表(可写多个，使用英文逗号分割)
admins = [123456789, 987654321]

# [rules] 规则设置
[rules]
# 一次最多获取的图片数量
max_num = 10
# 危险图库列表，在群聊中禁用
danger_galleries = ['三次元', '真人']
# 启用插件的群号列表，为空则所有群聊可用
enabled_groups = [123456789, 987654321]
# 本地图库的路径 (存放文本文件)
local_gallery_path = "local_galleries"
# 数据文件的路径 (用于存储用户添加的API等)
data_file_path = "data.json"
```



## 🛠️ 用户命令

### 基础使用

- **`图图`** - 获取一张随机图片
- **`图图 [数量]`** - 获取指定数量的图片（如：图图 3）
- **`图图 [图库名]`** - 从指定图库获取图片（如：图图 二次元）
- **`图图 [数量] [图库名]`** - 从指定图库获取指定数量的图片（如：图图 5 二次元）

### 帮助命令

- **`图图插件帮助`** - 显示插件的详细帮助信息



## 🔧 管理员命令

只有在 `admins` 列表中的用户才能使用以下命令：

### 图库管理

- **`图图插件接口管理`** - 查看所有图库和API
- **`图图插件接口管理 [图库名]`** - 查看指定图库的API列表
- **`图图插件接口管理 [图库名] + [API链接]`** - 添加API到指定图库
- **`图图插件接口管理 [图库名] - [API链接]`** - 从指定图库删除API

### 本地图库管理

- **`图图插件刷新本地图库`** - 从本地路径重新加载URL列表文件，本地图库增加新文件和修改文件，使用此命令进行热重载，无需重启麦麦主程序
- **`图图插件接口管理 [图库名] + 本地图库[文件名]`** - 将本地URL列表关联到指定图库

### 测试功能

- **`图图插件接口测试 [API链接]`** - 测试指定API是否可用
- **`图图插件图片测试 [图片URL]`** - 测试图片链接是否可访问

### 系统管理

- **`图图插件群管理`** - 查看已启用的群聊白名单



## 📁 本地图库配置

### 目录结构

```
setu_plugin/
├── local_galleries/          # 本地图库目录
│   ├── anime_urls.txt        # 二次元URL列表文件
│   ├── wallpaper_urls.txt    # 壁纸URL列表文件
│   ├── self_anime            # 无扩展名文件（Linux常见）
│   ├── acgdh.org2           # 自定义扩展名文件
│   └── ...                   # 其他文本文件
├── data.json                 # 数据文件（自动生成）
└── config.toml              # 配置文件（自动生成）
```

### URL列表文件格式

每个文本文件包含一个URL列表，支持多种文件格式，文件内容格式：

```
# anime_urls.txt 文件内容示例
https://api.lolicon.app/setu/v2
https://iw233.cn/api.php?sort=random

https://example.com/image1.jpg
https://example.com/image2.png
https://cdn.website.org/pic/123.jpeg
```

**格式要求：**
- 每行一个完整的URL（HTTP/HTTPS链接）
- 可以是API接口或直接的图片链接
- 支持带参数的URL（如 `?sort=random`）
- 空行会被自动忽略
- 支持多种文本编码（UTF-8、GBK、GB2312、Big5、Latin-1）
- 支持多种文件格式：`.txt`、`.text`、`.list`、`.urls`、`.conf`、`.cfg`、`.ini`、`.log` 以及无扩展名文件

**❌ 错误格式：**
- 不要使用逗号分割：`url1,url2,url3`
- 不要使用本地文件路径：`/path/to/image.jpg`
- 不要使用非HTTP协议：`ftp://example.com/image.jpg`

### 本地图库使用流程

1. **创建URL列表文件**
   ```bash
   # 在 local_galleries 目录下创建文本文件（支持多种格式）
   echo "https://api.lolicon.app/setu/v2" > local_galleries/anime_urls.txt
   echo "https://iw233.cn/api.php?sort=random" >> local_galleries/anime_urls.txt
   
   # 也可以创建无扩展名文件（Linux常见）
   echo "https://api.lolicon.app/setu/v2" > local_galleries/self_anime
   
   # 或自定义扩展名文件
   echo "https://api.lolicon.app/setu/v2" > local_galleries/acgdh.org2
   ```

2. **刷新本地图库**
   
   ```
   图图插件刷新本地图库
   ```
   
3. **关联到在线图库**
   ```
   # 使用 .txt 文件
   图图插件接口管理 二次元 + 本地图库anime_urls.txt
   
   # 使用无扩展名文件
   图图插件接口管理 二次元 + 本地图库self_anime
   
   # 使用自定义扩展名文件
   图图插件接口管理 二次元 + 本地图库acgdh.org2
   ```

4. **使用图库**
   ```
   图图 二次元
   ```




## 🔒 权限说明

### 管理员权限
- 非管理员使用管理命令时：
    - **私聊**: 显示"权限不足"提示
    - **群聊**: 静默失败，不显示任何消息

### 群聊限制

- 危险图库在群聊中自动禁用
- 可通过群聊白名单控制插件可用性

### 使用限制

- 单次最多获取图片数量由 `max_num` 配置控制
- 图库为空时会提示用户



## 接口api

- 接口不一定能用或稳定使用，请先用插件测试能否正常下载图片再进行绑定。

**二次元图片 api**

```url
https://image.anosu.top/pixiv/direct
https://api.lolicon.app/setu/v2
https://api.anosu.top/img/?sort=setu
https://api.anosu.top/img/?sort=pixiv&size=original
https://api.suyanw.cn/api/mao.php
https://t.alcy.cc/mp
https://t.alcy.cc/pc
https://api.yimian.xyz/img
https://www.loliapi.com/acg/pc/
https://www.loliapi.com/acg/pe/
https://www.loliapi.com/bg/```
```



**R18 图片 api**

```url
https://setu.yuban10703.xyz/setu?r18=1
https://image.anosu.top/pixiv/direct?r18=1
https://api.lolicon.app/setu/v2?r18=1
```



**三次元图片 api**

```url
https://api.lolimi.cn/API/meizi/api.php?type=image
https://v2.xxapi.cn/api/baisi?return=302
https://v2.xxapi.cn/api/heisi?return=302
http://api.sakura.gold/ksxjjtp
https://imgapi.cn/cos.php
```







## 🐛 常见问题

### Q: 插件无法获取图片？
A: 请检查：
1. 是否有可用的图库（在线或本地）
2. API链接是否有效
3. 网络连接是否正常

### Q: 本地图库无法加载？
A: 请检查：
1. 文件是否为有效的文本文件（支持 `.txt`、`.text`、`.list`、`.urls`、`.conf`、`.cfg`、`.ini`、`.log` 以及无扩展名文件）
2. 文件是否放在 `local_galleries` 目录下
3. URL格式是否正确（必须以http://或https://开头）
4. 是否执行了"图图插件刷新本地图库"命令
5. 是否通过管理命令将本地图库关联到了在线图库
6. 文件编码是否为支持的格式（UTF-8、GBK、GB2312、Big5、Latin-1）

### Q: 本地图库关联失败？
A: 请检查：
1. 是否先执行了"图图插件刷新本地图库"命令
2. 文件名是否正确（使用完整文件名，包括扩展名）
3. 管理命令格式：`图图插件接口管理 [图库名] + 本地图库[完整文件名]`
4. 对于无扩展名文件，直接使用文件名即可

### Q: 本地图库URL无效？
A: 请检查：
1. URL是否以http://或https://开头
2. URL是否可以正常访问
3. 是否是有效的图片链接或API接口
4. 网络连接是否正常

### Q: 群聊中无法使用？
A: 请检查：
1. 群号是否在白名单中（如果配置了白名单）
2. 是否尝试使用了危险图库
3. 插件是否已启用

### Q: 管理员命令无效？
A: 请检查：
1. QQ号是否在管理员列表中
2. 命令格式是否正确
3. 插件是否正常加载