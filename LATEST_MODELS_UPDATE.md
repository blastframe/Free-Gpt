# Free GPT v1.3.3+ - Latest Models & Enhanced Dependency Management

## New Features

### 🚀 **Latest AI Models Added**

The extension now includes the newest and most powerful AI models:

#### **OpenAI GPT Models**

- **GPT-5** - Latest flagship model
- **GPT-5 Mini** - Faster, cost-effective version
- **ChatGPT-4O Latest** - Most recent ChatGPT variant
- **GPT-4 Turbo** - Enhanced GPT-4 with better performance

#### **Anthropic Claude Models**

- **Claude 4 Sonnet** - Latest Claude model with advanced reasoning
- **Claude 3.5 Sonnet** - Enhanced version of Claude 3
- **Claude 3 Opus** - Most capable Claude 3 model

#### **Google Gemini Models**

- **Gemini 1.5 Pro** - Advanced reasoning and longer context
- **Gemini 1.5 Flash** - Fast, efficient processing

#### **Meta LLaMA Models**

- **LLaMA 3.2 11B & 90B** - Latest LLaMA variants
- **LLaMA 3.1 8B, 70B, 405B** - Full LLaMA 3.1 suite

#### **Specialized Models**

- **Perplexity** - Search-enhanced AI responses
- **O1 Preview & O1 Mini** - Advanced reasoning models
- **O3 Mini** - Latest reasoning model
- **DeepSeek Coder** - Specialized for programming
- **Codestral** - Advanced code generation

### 🔧 **Enhanced Dependency Management**

#### **Automatic Dependency Checking**

- Extension now checks all dependencies on startup
- Shows clear status messages for missing dependencies
- Automatic popup notification if setup is required

#### **Improved Installation Process**

- Enhanced dependency installer with progress tracking
- Better error handling and user feedback
- Supports additional dependencies: `nest_asyncio`, `aiohttp`

#### **Smart Preferences Panel**

- **Setup Required**: Clear warning with install button when dependencies missing
- **Update Available**: Notification when newer versions are available
- **All Ready**: Confirmation when everything is installed and working
- **Version Display**: Shows installed versions of key components

### 📋 **Model Configuration System**

#### **Active Models List**

The extension now uses a curated list of active, working models stored in `data/models_config.json`:

- 30+ carefully selected AI models
- Deprecated models automatically filtered out
- Regular updates as new models become available

#### **Fallback System**

- Primary: Uses curated active models list
- Secondary: Falls back to g4f library models
- Tertiary: Basic model set if all else fails

## Technical Improvements

### **Registration Process**

```python
def register():
    # Check dependencies on registration
    deps_available = check_and_install_dependencies()

    # Show setup notification if needed
    if not deps_available:
        bpy.app.timers.register(show_deps_message, first_interval=1.0)
```

### **Comprehensive Dependency Check**

```python
def check_and_install_dependencies():
    missing_deps = []

    # Check core dependencies
    for module in ["g4f", "rich", "nest_asyncio", "aiohttp"]:
        try:
            __import__(module)
        except ImportError:
            missing_deps.append(module)

    return len(missing_deps) == 0
```

### **Smart Model Loading**

```python
def get_models():
    # 1. Load from active models config
    # 2. Merge with g4f available models
    # 3. Filter deprecated models
    # 4. Provide fallback models
```

## User Experience Improvements

### **Visual Status Indicators**

- ⚠️ **Setup Required** - Clear warning with action button
- 🔄 **Update Available** - Easy update notification
- ✅ **All Ready** - Confirmation everything works
- 🌐 **Connection Status** - Internet connectivity feedback

### **Enhanced Error Handling**

- Graceful fallbacks if dependencies fail
- Clear error messages with actionable solutions
- Non-blocking operation when dependencies missing

### **Installation Workflow**

1. **First Install**: Extension detects missing dependencies
2. **Popup Notice**: Shows setup required message
3. **One-Click Install**: Click install button in preferences
4. **Progress Feedback**: Real-time installation status
5. **Ready to Use**: Immediate access to all models

## Model Availability

The extension now provides access to **30+ AI models** including:

- The latest **GPT-5** models from OpenAI
- **Claude 4 Sonnet** from Anthropic
- **Perplexity** search-enhanced responses
- **LLaMA 3.2** latest models from Meta
- **Gemini 1.5** advanced models from Google
- **O3 Mini** reasoning models
- **Specialized coding models** like DeepSeek Coder

## Version Information

- **Current Version**: v1.3.3+
- **Blender Compatibility**: 4.2+ (Extensions), 3.5+ (Legacy)
- **Dependencies**: g4f, rich, nest_asyncio, aiohttp
- **Package Size**: ~25MB (includes all dependencies)

## Installation & Usage

1. **Install Extension**: Load `free_gpt_v1.3.3.zip` in Blender
2. **Install Dependencies**: Click "Install Dependencies" if prompted
3. **Select Model**: Choose from 30+ available AI models
4. **Start Creating**: Use AI assistance in 3D viewport or text editor

The extension is now more robust, user-friendly, and provides access to the latest AI capabilities!
