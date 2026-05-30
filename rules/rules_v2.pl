% 合规性检查规则 v2.0.0
% 新增：时间窗口语义支持

% 规则1: 禁止前端直接调用数据库
violation(front_end_calls_database(Caller, Callee)) :-
    calls(Caller, Callee, _),
    layer(Caller, "frontend"),
    layer(Callee, "database").

% 规则2: 微服务之间必须通过消息队列通信
violation(direct_microservice_call(Caller, Callee, Protocol)) :-
    calls(Caller, Callee, Protocol),
    service(Caller, "microservice", _),
    service(Callee, "microservice", _),
    Protocol \= "amqp".

% 规则3: 检查循环依赖
violation(circular_dependency(A, B)) :-
    depends_on(A, B, _),
    depends_on(B, A, _),
    A @< B.

% 规则4: 前端只能调用 API 网关
violation(frontend_calls_non_gateway(Caller, Callee)) :-
    calls(Caller, Callee, _),
    layer(Caller, "frontend"),
    layer(Callee, Layer),
    Layer \= "backend",
    service(Callee, Type, _),
    Type \= "gateway".

% 规则5: 检查过去 7 天内是否有违规记录（时间窗口）
violation(recent_violation_within_7d(Service, ViolationType)) :-
    within("7d", violation_type(ViolationType)),
    violation(V),
    V =.. [ViolationType, Service|_],
    layer(Service, "backend").

% 规则6: 检查过去 24 小时内特定服务之间的调用
violation(recent_direct_call_24h(Caller, Callee)) :-
    within("24h", call_between(Caller, Callee)),
    service(Caller, "microservice", _),
    service(Callee, "microservice", _).

% 递归规则: 传递依赖（使用否定即失败）
transitive_call(A, B) :- calls(A, B, _).
transitive_call(A, B) :-
    calls(A, C, _),
    transitive_call(C, B).

% 时间窗口辅助谓词：检查组件是否属于某个服务
component_in_service(Component, Service) :-
    component(Component, _, _, Service).

% 检查某个服务的所有依赖
service_dependencies(Service, Dependency) :-
    depends_on(Service, Dependency, _).

% 合规性检查辅助谓词
compliant_check(Result) :-
    findall(V, violation(V), Violations),
    length(Violations, 0),
    Result = "compliant".

compliant_check(Result) :-
    findall(V, violation(V), Violations),
    length(Violations, N),
    N > 0,
    Result = "non_compliant".

% 获取所有违规
get_all_violations(Violations) :-
    findall(V, violation(V), Violations).

% 按类型获取违规
get_violations_by_type(Type, Violations) :-
    findall(V, (violation(V), V =.. [Type|_]), Violations).

% 检查特定服务的违规
get_service_violations(Service, Violations) :-
    findall(
        V,
        (
            violation(V),
            (
                V =.. [_, Service, _]
            ;
                V =.. [_, Service, _, _]
            )
        ),
        Violations
    ).

% 时间窗口增强版：获取过去 N 天内的违规
get_recent_violations(Window, Violations) :-
    within(Window, violation),
    findall(V, violation(V), Violations).

% 时间窗口增强版：获取过去 N 天内特定类型的违规
get_recent_violations_by_type(Window, Type, Violations) :-
    within(Window, violation_type(Type)),
    findall(V, (violation(V), V =.. [Type|_]), Violations).

% 时间窗口增强版：检查过去 N 天内是否合规
recent_compliant_check(Window, Result) :-
    within(Window, violation),
    findall(V, violation(V), Violations),
    length(Violations, 0),
    Result = "compliant".

recent_compliant_check(Window, Result) :-
    within(Window, violation),
    findall(V, violation(V), Violations),
    length(Violations, N),
    N > 0,
    Result = "non_compliant".
