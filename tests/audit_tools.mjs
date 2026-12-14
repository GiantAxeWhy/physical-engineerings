// Exercise the actual extension with an in-memory tool registry and relay.
import assert from "node:assert/strict";
import http from "node:http";
import { registerHooks } from "node:module";
import { Readable, Writable } from "node:stream";

const factories = ["Read", "Write", "Edit", "Bash"].map(name =>
    `export const create${name}ToolDefinition = (_, {operations}) => ({
        name: "${name.toLowerCase()}", execute: (_, args) =>
            operations.exec(args.command, "/task", {onData() {}})
    });`).join("\n");
const modules = new Map([
    ["@earendil-works/pi-coding-agent", factories],
    ["typebox", "export const Type = new Proxy({}, {get: () => (...args) => ({args})});"],
]);
registerHooks({
    resolve(name, context, next) {
        if (!modules.has(name)) return next(name, context);
        return {url: "data:text/javascript," + encodeURIComponent(modules.get(name)), shortCircuit: true};
    },
});

process.env.TASK_READ_ONLY = "1";
process.env.TASK_ENABLE_ENG_TOOLS = "1";
process.env.TASK_WORKDIR = "/task";
process.env.TASK_RELAY_URL = "http://fixture";
const commands = [];
http.request = (options, respond) => new Writable({
    write(chunk, _encoding, done) {
        assert.equal(options.path, "/exec");
        commands.push(JSON.parse(chunk).command);
        const response = Readable.from([Buffer.from('{"exit_code":0,"output":"4"}')]);
        response.statusCode = 200;
        respond(response);
        done();
    },
});

const {default: register} = await import("../task-tools.ts");
const tools = new Map();
register({on() {}, registerTool(tool) { tools.set(tool.name, tool); }});
assert.deepEqual([...tools.keys()].sort(), ["bash", "eng_inspect", "eng_view", "read"]);
const [inspectFields] = tools.get("eng_inspect").parameters.args;
for (const field of ["expected_delta", "delta_tol", "min_delta", "max_delta"]) {
    assert.ok(Object.hasOwn(inspectFields, field), field);
}
const command = "python3 -c 'print(2 + 2)'";
await tools.get("bash").execute("audit", {command});
assert.deepEqual(commands, ["cd '/task' || exit 1\n" + command]);
