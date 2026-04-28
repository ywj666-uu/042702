import importlib
import inspect
from typing import Dict, Any, Optional, Callable, List, Type
from dataclasses import dataclass, field


@dataclass
class RegisteredModule:
    module_name: str
    class_name: Optional[str] = None
    instance: Optional[Any] = None
    methods: Dict[str, Callable] = field(default_factory=dict)
    attributes: Dict[str, Any] = field(default_factory=dict)


class ModuleLoader:
    def __init__(self):
        self._registered_modules: Dict[str, RegisteredModule] = {}
        self._handlers: Dict[str, Callable] = {}
        self._instances: Dict[str, Any] = {}
    
    def import_module(self, module_name: str) -> Any:
        try:
            module = importlib.import_module(module_name)
            return module
        except ImportError as e:
            raise ValueError(f"无法导入模块: {module_name}, 错误: {e}")
    
    def get_class(self, module: Any, class_name: str) -> Type:
        if not hasattr(module, class_name):
            raise ValueError(f"模块中不存在类: {class_name}")
        cls = getattr(module, class_name)
        if not inspect.isclass(cls):
            raise ValueError(f"{class_name} 不是一个类")
        return cls
    
    def create_instance(self, 
                       module_name: str,
                       class_name: str,
                       instance_name: Optional[str] = None,
                       *args, **kwargs) -> Any:
        module = self.import_module(module_name)
        cls = self.get_class(module, class_name)
        
        instance = cls(*args, **kwargs)
        
        if instance_name:
            self._instances[instance_name] = instance
        
        return instance
    
    def get_instance(self, instance_name: str) -> Optional[Any]:
        return self._instances.get(instance_name)
    
    def register_handler(self, 
                         handler_name: str,
                         handler: Callable,
                         instance: Optional[Any] = None) -> None:
        if instance:
            bound_method = handler.__get__(instance, type(instance))
            self._handlers[handler_name] = bound_method
        else:
            self._handlers[handler_name] = handler
    
    def register_instance_methods(self, 
                                   instance: Any,
                                   instance_name: Optional[str] = None,
                                   method_prefix: str = "handle_") -> None:
        for name, method in inspect.getmembers(instance, predicate=inspect.ismethod):
            if name.startswith(method_prefix):
                self._handlers[name] = method
        
        if instance_name:
            self._instances[instance_name] = instance
    
    def get_handler(self, handler_name: str) -> Optional[Callable]:
        return self._handlers.get(handler_name)
    
    def call_handler(self, handler_name: str, *args, **kwargs) -> Any:
        handler = self.get_handler(handler_name)
        if not handler:
            raise ValueError(f"未注册的处理器: {handler_name}")
        
        return handler(*args, **kwargs)
    
    def has_handler(self, handler_name: str) -> bool:
        return handler_name in self._handlers
    
    def list_handlers(self) -> List[str]:
        return list(self._handlers.keys())
    
    def register_module(self, 
                        module_name: str,
                        class_name: Optional[str] = None,
                        instance_args: tuple = (),
                        instance_kwargs: dict = None,
                        auto_register_methods: bool = True,
                        method_prefix: str = "handle_") -> RegisteredModule:
        module = self.import_module(module_name)
        instance = None
        methods = {}
        
        if class_name:
            cls = self.get_class(module, class_name)
            kwargs = instance_kwargs or {}
            instance = cls(*instance_args, **kwargs)
            
            if auto_register_methods:
                for name, method in inspect.getmembers(instance, predicate=inspect.ismethod):
                    if name.startswith(method_prefix):
                        methods[name] = method
                        self._handlers[name] = method
        
        reg_module = RegisteredModule(
            module_name=module_name,
            class_name=class_name,
            instance=instance,
            methods=methods
        )
        
        self._registered_modules[module_name] = reg_module
        
        return reg_module
    
    def unregister_module(self, module_name: str) -> bool:
        if module_name in self._registered_modules:
            reg_module = self._registered_modules[module_name]
            
            for method_name in reg_module.methods:
                if method_name in self._handlers:
                    del self._handlers[method_name]
            
            del self._registered_modules[module_name]
            return True
        return False
    
    def clear(self) -> None:
        self._registered_modules.clear()
        self._handlers.clear()
        self._instances.clear()


module_loader = ModuleLoader()
