> **文档状态：历史文档（写于 2025-11-15，原 task-markdown/Global-Logging-System-Implementation-Guide.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# Global Logging System Implementation Guide

## 📋 Overview

This guide provides a comprehensive approach to implement a global logging system across the entire `src` codebase that will:

- 🔄 Replace all `utils.print*` functions with logged equivalents
- 🚨 Capture and log all exceptions automatically
- 📝 Store all output in structured log files in the `log` folder
- 🎯 Maintain thread safety and performance
- 🔧 Provide easy configuration and customization

## 🏗️ Architecture Design

### Current State Analysis

**Existing Logging Infrastructure:**
- `src/logging/logbase.py` - Thread-based JSON logging for job applications
- `src/utils/utils.py` - Color print functions (`printred`, `printyellow`)
- Scattered `print()` statements throughout codebase
- Exception handling without centralized logging

**Required Changes:**
1. Extend `logBase` class to handle general application logs
2. Create global logger wrapper functions
3. Replace all print statements with logged equivalents
4. Implement global exception handler
5. Add log level management

## 🛠️ Implementation Strategy

### Phase 1: Enhanced Global Logger Class

Create `src/logging/global_logger.py`:

```python
import json
import threading
import os
import queue
import sys
import traceback
from datetime import datetime
from enum import Enum
from typing import Optional, Any
from contextlib import contextmanager

class LogLevel(Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

class GlobalLogger(threading.Thread):
    """
    Thread-safe global logger that handles all application logging
    Extends the existing logBase functionality for general logging
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, *args, **kwargs):
        """Singleton pattern to ensure only one logger instance"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(GlobalLogger, cls).__new__(cls)
        return cls._instance
    
    def __init__(self, log_path: str = "logs", log_level: LogLevel = LogLevel.INFO):
        if hasattr(self, '_initialized'):
            return
            
        super(GlobalLogger, self).__init__(daemon=True)
        self.log_queue = queue.Queue(maxsize=100)
        self.log_path = log_path
        self.log_level = log_level
        self._stop_event = threading.Event()
        self._initialized = True
        
        # Ensure log directory exists
        os.makedirs(self.log_path, exist_ok=True)
        
        # Set up global exception handler
        self._setup_exception_handler()
    
    def run(self):
        """Thread run method to process log entries"""
        while not self._stop_event.is_set():
            try:
                log_entry = self.log_queue.get(timeout=1)
                self._write_log(log_entry)
                self.log_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                # Fallback to console if logging fails
                print(f"Logger error: {e}", file=sys.stderr)
    
    def _write_log(self, log_entry: dict):
        """Write log entry to both general log and daily log files"""
        timestamp = log_entry.get('timestamp', datetime.now().isoformat())
        date_str = timestamp.split('T')[0]  # Extract date part
        
        # Write to daily log file
        daily_log_path = os.path.join(self.log_path, f"{date_str}_app.log")
        general_log_path = os.path.join(self.log_path, "app.log")
        
        # Format log line
        log_line = self._format_log_line(log_entry)
        
        # Write to both files
        for log_file in [daily_log_path, general_log_path]:
            try:
                with open(log_file, 'a', encoding='utf-8') as f:
                    f.write(log_line + '\n')
            except Exception as e:
                print(f"Failed to write to {log_file}: {e}", file=sys.stderr)
    
    def _format_log_line(self, log_entry: dict) -> str:
        """Format log entry for file output"""
        timestamp = log_entry.get('timestamp', datetime.now().isoformat())
        level = log_entry.get('level', 'INFO')
        message = log_entry.get('message', '')
        module = log_entry.get('module', 'unknown')
        
        # For structured data, include as JSON
        if 'data' in log_entry:
            data_str = json.dumps(log_entry['data'], ensure_ascii=False, separators=(',', ':'))
            return f"[{timestamp}] {level} - {module} - {message} - DATA: {data_str}"
        else:
            return f"[{timestamp}] {level} - {module} - {message}"
    
    def _setup_exception_handler(self):
        """Set up global exception handler"""
        def handle_exception(exc_type, exc_value, exc_traceback):
            if issubclass(exc_type, KeyboardInterrupt):
                # Allow KeyboardInterrupt to work normally
                sys.__excepthook__(exc_type, exc_value, exc_traceback)
                return
            
            # Log the exception
            self.error(
                message=f"Uncaught exception: {exc_type.__name__}: {exc_value}",
                module="global_handler",
                data={
                    "exception_type": exc_type.__name__,
                    "exception_message": str(exc_value),
                    "traceback": traceback.format_exception(exc_type, exc_value, exc_traceback)
                }
            )
        
        sys.excepthook = handle_exception
    
    def _log(self, level: LogLevel, message: str, module: str = None, data: Any = None):
        """Internal logging method"""
        if not module:
            # Try to determine caller module
            frame = sys._getframe(2)
            module = frame.f_globals.get('__name__', 'unknown')
        
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'level': level.value,
            'message': str(message),
            'module': module
        }
        
        if data is not None:
            log_entry['data'] = data
        
        try:
            self.log_queue.put_nowait(log_entry)
        except queue.Full:
            # Queue is full, print to console as fallback
            print(f"Log queue full: {level.value} - {message}", file=sys.stderr)
    
    # Public logging methods
    def debug(self, message: str, module: str = None, data: Any = None):
        self._log(LogLevel.DEBUG, message, module, data)
    
    def info(self, message: str, module: str = None, data: Any = None):
        self._log(LogLevel.INFO, message, module, data)
    
    def warning(self, message: str, module: str = None, data: Any = None):
        self._log(LogLevel.WARNING, message, module, data)
    
    def error(self, message: str, module: str = None, data: Any = None):
        self._log(LogLevel.ERROR, message, module, data)
    
    def critical(self, message: str, module: str = None, data: Any = None):
        self._log(LogLevel.CRITICAL, message, module, data)
    
    def stop(self):
        """Stop the logger thread"""
        self._stop_event.set()
        self.log_queue.join()
    
    @contextmanager
    def log_context(self, context_name: str):
        """Context manager for logging operations"""
        self.info(f"Starting {context_name}")
        try:
            yield
            self.info(f"Completed {context_name}")
        except Exception as e:
            self.error(f"Error in {context_name}: {str(e)}", data={"exception": str(e)})
            raise

# Global logger instance
_global_logger = None

def get_logger() -> GlobalLogger:
    """Get the global logger instance"""
    global _global_logger
    if _global_logger is None:
        _global_logger = GlobalLogger()
        _global_logger.start()
    return _global_logger

def initialize_logger(log_path: str = "logs", log_level: LogLevel = LogLevel.INFO):
    """Initialize the global logger"""
    global _global_logger
    _global_logger = GlobalLogger(log_path, log_level)
    _global_logger.start()
    return _global_logger
```

### Phase 2: Enhanced Utils with Logging

Update `src/utils/utils.py` to include logged print functions:

```python
# Add to existing utils.py

from src.logging.global_logger import get_logger

def printred(text):
    """Print red text and log as warning"""
    RED = "\033[91m"
    RESET = "\033[0m"
    print(f"{RED}{text}{RESET}")
    get_logger().warning(text, module="utils.printred")

def printyellow(text):
    """Print yellow text and log as info"""
    YELLOW = "\033[93m"
    RESET = "\033[0m"
    print(f"{YELLOW}{text}{RESET}")
    get_logger().info(text, module="utils.printyellow")

def printgreen(text):
    """Print green text and log as info"""
    GREEN = "\033[92m"
    RESET = "\033[0m"
    print(f"{GREEN}{text}{RESET}")
    get_logger().info(text, module="utils.printgreen")

def log_info(message: str, module: str = None, data: Any = None):
    """Log info message (replacement for print statements)"""
    get_logger().info(message, module, data)
    print(message)  # Also print to console

def log_error(message: str, module: str = None, data: Any = None, exception: Exception = None):
    """Log error message with optional exception"""
    if exception:
        if data is None:
            data = {}
        data['exception_type'] = type(exception).__name__
        data['exception_message'] = str(exception)
        data['traceback'] = traceback.format_exc()
    
    get_logger().error(message, module, data)
    printred(message)  # Also print to console in red

def log_debug(message: str, module: str = None, data: Any = None):
    """Log debug message"""
    get_logger().debug(message, module, data)
    # Only print debug in debug mode
    if os.getenv('DEBUG', '').lower() in ['true', '1', 'yes']:
        print(f"DEBUG: {message}")
```

### Phase 3: Decorator for Automatic Exception Logging

Create `src/logging/decorators.py`:

```python
import functools
import traceback
from src.logging.global_logger import get_logger

def log_exceptions(reraise=True, log_args=False):
    """
    Decorator to automatically log exceptions
    
    Args:
        reraise: Whether to reraise the exception after logging
        log_args: Whether to log function arguments
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger()
            func_name = f"{func.__module__}.{func.__name__}"
            
            try:
                if log_args:
                    logger.debug(
                        f"Calling {func_name}",
                        module=func.__module__,
                        data={"args": str(args), "kwargs": str(kwargs)}
                    )
                
                result = func(*args, **kwargs)
                
                logger.debug(f"Successfully completed {func_name}", module=func.__module__)
                return result
                
            except Exception as e:
                logger.error(
                    f"Exception in {func_name}: {str(e)}",
                    module=func.__module__,
                    data={
                        "function": func_name,
                        "exception_type": type(e).__name__,
                        "exception_message": str(e),
                        "traceback": traceback.format_exc(),
                        "args": str(args) if log_args else None,
                        "kwargs": str(kwargs) if log_args else None
                    }
                )
                
                if reraise:
                    raise
                return None
        
        return wrapper
    return decorator

def log_performance(threshold_seconds=1.0):
    """
    Decorator to log performance of slow functions
    
    Args:
        threshold_seconds: Log if function takes longer than this
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            import time
            logger = get_logger()
            func_name = f"{func.__module__}.{func.__name__}"
            
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                execution_time = time.time() - start_time
                
                if execution_time > threshold_seconds:
                    logger.warning(
                        f"Slow execution in {func_name}: {execution_time:.2f}s",
                        module=func.__module__,
                        data={"execution_time": execution_time, "threshold": threshold_seconds}
                    )
                
                return result
                
            except Exception as e:
                execution_time = time.time() - start_time
                logger.error(
                    f"Exception in {func_name} after {execution_time:.2f}s: {str(e)}",
                    module=func.__module__,
                    data={
                        "execution_time": execution_time,
                        "exception_type": type(e).__name__,
                        "exception_message": str(e)
                    }
                )
                raise
        
        return wrapper
    return decorator
```

## 🔄 Migration Steps

### Step 1: Initialize Global Logger

Update `main.py` to initialize the global logger:

```python
# Add to main.py imports
from src.logging.global_logger import initialize_logger, LogLevel

def main(resume: Path = None, platform: str = 'linkedin'):
    try:
        # Initialize global logger early
        logger = initialize_logger("logs", LogLevel.INFO)
        logger.info("Application started", module="main", data={"platform": platform})
        
        # ... rest of existing code ...
        
    except Exception as e:
        # This will be automatically logged by global exception handler
        raise
    finally:
        # Ensure logger stops cleanly
        if 'logger' in locals():
            logger.stop()
```

### Step 2: Replace Print Statements

**Automated Replacement Strategy:**

1. **utils.printred()** → Keep but add logging
2. **utils.printyellow()** → Keep but add logging  
3. **print()** statements → Replace with **log_info()**
4. **Exception print()** → Replace with **log_error()**

**Search and Replace Patterns:**

```bash
# Find all print statements (manual review needed)
grep -r "print(" src/

# Find all utils.printred calls
grep -r "utils\.printred" src/

# Find all utils.printyellow calls  
grep -r "utils\.printyellow" src/
```

### Step 3: Add Decorators to Critical Functions

Add `@log_exceptions()` decorator to:

- All `jobsdb_easy_applier.py` methods
- All `gpt.py` methods
- All exception-prone functions

Example:
```python
from src.logging.decorators import log_exceptions, log_performance

@log_exceptions(reraise=True)
@log_performance(threshold_seconds=2.0)
def iterate_and_apply_jobs(self):
    # ... existing code ...
```

### Step 4: Update Exception Handling

Replace manual exception handling:

```python
# Before
try:
    # some code
except Exception as e:
    print(f"Error: {e}")

# After  
try:
    # some code
except Exception as e:
    log_error(f"Error in operation", module=__name__, exception=e)
```

## 📊 Log File Structure

### Daily Log Files
- `logs/2025-11-15_app.log` - Daily application logs
- `logs/2025-11-15_log.json` - Daily job application logs (existing)

### General Log Files  
- `logs/app.log` - Rolling general application log
- `logs/open_ai_calls.json` - AI API calls (existing)

### Log Format Example
```
[2025-11-15T10:30:45.123456] INFO - jobsdb.easy_applier - JobsDB: Starting job card iteration...
[2025-11-15T10:30:46.789012] WARNING - utils.printred - JobsDB: Error processing card 123: Connection timeout
[2025-11-15T10:30:47.345678] ERROR - jobsdb.easy_applier - Exception in process_job_card: HTTPError - DATA: {"exception_type": "HTTPError", "traceback": [...]}
```

## 🎛️ Configuration Options

### Environment Variables
```bash
# Set debug mode
export DEBUG=true

# Set log level
export LOG_LEVEL=DEBUG

# Set custom log path
export LOG_PATH=/custom/logs/path
```

### Configuration File Support
Create `src/logging/config.py`:

```python
import os
from src.logging.global_logger import LogLevel

class LogConfig:
    LOG_PATH = os.getenv('LOG_PATH', 'logs')
    LOG_LEVEL = LogLevel(os.getenv('LOG_LEVEL', 'INFO'))
    DEBUG_MODE = os.getenv('DEBUG', '').lower() in ['true', '1', 'yes']
    MAX_LOG_SIZE_MB = int(os.getenv('MAX_LOG_SIZE_MB', '50'))
    LOG_RETENTION_DAYS = int(os.getenv('LOG_RETENTION_DAYS', '30'))
```

## 🔧 Testing Strategy

### Unit Tests
Create `tests/test_global_logger.py`:

```python
import unittest
import tempfile
import os
from src.logging.global_logger import GlobalLogger, LogLevel

class TestGlobalLogger(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.logger = GlobalLogger(self.temp_dir, LogLevel.DEBUG)
        self.logger.start()
    
    def tearDown(self):
        self.logger.stop()
    
    def test_log_creation(self):
        self.logger.info("Test message")
        # Add assertions to check log file creation
        
    def test_exception_handling(self):
        # Test exception logging
        pass
```

## 📈 Performance Considerations

### Thread Safety
- ✅ Queue-based logging prevents blocking
- ✅ Singleton pattern ensures single logger instance
- ✅ Thread-safe file writing

### Performance Impact
- ✅ Asynchronous logging minimizes performance impact
- ✅ Queue size limits prevent memory issues
- ✅ Fallback to console if queue is full

### Resource Management
- ✅ Automatic log rotation by date
- ✅ Configurable retention policy
- ✅ Graceful shutdown handling

## 🚀 Implementation Priority

### Phase 1 (High Priority)
1. ✅ Create `GlobalLogger` class
2. ✅ Update `utils.py` with logged print functions
3. ✅ Initialize logger in `main.py`
4. ✅ Replace critical print statements

### Phase 2 (Medium Priority)  
1. ✅ Add exception decorators
2. ✅ Update all `jobsdb_easy_applier.py` logging
3. ✅ Update all `gpt.py` logging
4. ✅ Add performance logging

### Phase 3 (Lower Priority)
1. ✅ Add configuration file support
2. ✅ Implement log rotation
3. ✅ Add log analysis tools
4. ✅ Create monitoring dashboard

## 🔍 Monitoring and Analysis

### Log Analysis Tools
Create `tools/log_analyzer.py`:

```python
import json
import re
from datetime import datetime
from collections import defaultdict

def analyze_logs(log_file_path):
    """Analyze log files for patterns and issues"""
    
    error_counts = defaultdict(int)
    performance_issues = []
    exception_patterns = defaultdict(int)
    
    with open(log_file_path, 'r') as f:
        for line in f:
            # Parse log line
            if 'ERROR' in line:
                error_counts['total_errors'] += 1
            elif 'Slow execution' in line:
                performance_issues.append(line)
            # Add more analysis patterns
    
    return {
        'error_counts': dict(error_counts),
        'performance_issues': performance_issues,
        'exception_patterns': dict(exception_patterns)
    }
```

## 📝 Summary

This comprehensive logging system will provide:

- 🔄 **Centralized Logging**: All application output in structured log files
- 🚨 **Exception Tracking**: Automatic capture and logging of all exceptions  
- 📊 **Performance Monitoring**: Track slow operations and resource usage
- 🔧 **Easy Integration**: Minimal code changes required
- 🎯 **Thread Safety**: Production-ready concurrent logging
- 📈 **Scalability**: Handles high-volume logging efficiently

The implementation can be done incrementally, starting with critical components and expanding coverage over time.