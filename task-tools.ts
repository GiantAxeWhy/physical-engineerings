// Copyright 2026 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

/**
 * Routes pi's read, write, edit, and bash tools to the task container through
 * the taskbridge Relay (TASK_RELAY_URL). The tools resolve relative paths and
 * run commands in the task's working directory (TASK_WORKDIR).
 */
import {
  type ExtensionAPI,
  createBashToolDefinition,
  createEditToolDefinition,
  createReadToolDefinition,
  createWriteToolDefinition,
} from '@earendil-works/pi-coding-agent';
import { Type } from 'typebox';
import {randomBytes} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import http from 'node:http';
import {tmpdir} from 'node:os';
import path from 'node:path';

const RELAY = process.env.TASK_RELAY_URL ?? "";
const WORKDIR = process.env.TASK_WORKDIR ?? "/";
const READ_ONLY = process.env.TASK_READ_ONLY === "1";
const PHASE_DEADLINE_MS = Number(process.env.TASK_PHASE_DEADLINE_MS || Infinity);
const MAX_EXEC_SEC = 600;
const INLINE_OUTPUT_LIMIT = 24_000;
const OUTPUT_EDGE = 8_000;
const IMAGES: Record<string, string> = {
	".png": "image/png",
	".jpg": "image/jpeg",
	".jpeg": "image/jpeg",
	".gif": "image/gif",
	".webp": "image/webp",
};

interface RelayResponse {
	ok?: boolean;
	error?: string;
	truncated?: boolean;
	size?: number;
	content_b64?: string;
	output?: string;
	timed_out?: boolean;
	exit_code: number;
}

function relay(route: string, body: object): Promise<RelayResponse> {
	const url = new URL(`${RELAY}/${route}`);
	const data = Buffer.from(JSON.stringify(body));
	return new Promise((resolve, reject) => {
		const req = http.request(
			{
				hostname: url.hostname,
				port: url.port,
				path: url.pathname,
				method: "POST",
				headers: { "Content-Type": "application/json", "Content-Length": data.length },
			},
			(res) => {
				const chunks: Buffer[] = [];
				res.on("data", (chunk) => chunks.push(chunk));
				res.on("end", () => {
					try {
						const out = JSON.parse(Buffer.concat(chunks).toString() || "{}") as RelayResponse;
						if (res.statusCode !== 200) reject(new Error(out.error ?? `relay answered ${res.statusCode}`));
						else if (out.ok === false) reject(new Error(out.error));
						else resolve(out);
					} catch (err) {
						reject(err);
					}
				});
			},
		);
		req.on("error", reject);
		req.end(data);
	});
}

function quote(s: string): string {
	return `'${s.replace(/'/g, `'\\''`)}'`;
}

/**
 * Wraps `tool` so relative paths (e.g., "../data.csv") resolve and commands
 * start in `workdir`.
 *
 * `pi` uses the cwd of the context passed to a tool (which defaults to pi's own
 * scratch directory), so the tool receives a derived context whose `cwd` is
 * `workdir`. `Object.create` preserves the context's other properties, which pi
 * reads lazily.
 */
// tslint:disable-next-line:no-any
export function inTask(tool: any, workdir: string): any {
	return {
		...tool,
		// tslint:disable-next-line:no-any
		execute: (id: string, params: unknown, signal: unknown, onUpdate: unknown, ctx: any) =>
			tool.execute(id, params, signal, onUpdate, ctx && Object.create(ctx, { cwd: { value: workdir } })),
	};
}

/**
 * Returns a bash call's time limit in seconds: pi's `timeout` when it is a
 * positive number (or numeric string), capped at `max`. Zero, a negative
 * number, or an omitted value returns `max`, since 0 represents "no limit" in
 * pi.
 */
export function execLimit(timeout: unknown, max: number): number {
	const seconds = typeof timeout === "string" && timeout.trim() !== "" ? Number(timeout) : timeout;
	const usable = typeof seconds === "number" && Number.isFinite(seconds) && seconds > 0;
	return usable ? Math.max(1, Math.ceil(Math.min(seconds, max))) : max;
}

/**
 * Formats `exec` output as shown by a bash call, appending a truncation notice
 * at the end when the evaluator cut the middle of the output.
 */
export function execOutput(output: string, truncated: boolean): string {
	const note = "\n[the output was over 100 KB, so its middle was cut; write it to a file and read that in parts]\n";
	return truncated ? output + note : output;
}

/**
 * Returns true if `p` is pi's own temporary log file holding a long command's
 * output (`<tmp>/pi-bash-<16 hex>.log`), which stays local to the harness.
 */
export function isLocalTemp(p: string, tmp: string): boolean {
	return path.dirname(p) === tmp && /^pi-[a-z]+-[0-9a-f]{16}\.log$/.test(path.basename(p));
}

const helperPath = "/tmp/_ple_tools/eng_tools.py";
const engScratch = READ_ONLY ? "/tmp/_ple_audit/eng" : "/tmp/_ple_work/eng";
const ops = ["inventory", "find", "entities", "measure", "cells", "recalc"];
const choice = (values: string[]) => Type.String({enum: values});
const strings = Type.Array(Type.String());
const numbers = Type.Array(Type.Number());
const opt = Type.Optional;
const inspectParams = Type.Object({
    op: choice(ops), roots: opt(strings), ref: opt(Type.String()), refs: opt(strings),
    query: opt(Type.String()), kind: opt(choice(["text", "table", "clause"])), page: opt(Type.Integer({minimum: 1})),
    layer: opt(Type.String()), ifc_class: opt(Type.String()), storey: opt(Type.String()),
    region: opt(numbers), relation: opt(choice(["distance", "nearest", "clearance", "clash"])),
    a: opt(strings), b: opt(strings), threshold_m: opt(Type.Number({minimum: 0})), scale: opt(Type.Number()),
    range: opt(Type.String()), set: opt(Type.Array(Type.Object({cell: Type.String(), value: Type.Number()}))),
    expected_delta: opt(Type.Number()), delta_tol: opt(Type.Number({minimum: 0, default: 0.01})),
    min_delta: opt(Type.Number()), max_delta: opt(Type.Number()),
    watch: opt(strings), cursor: opt(Type.String()), limit: opt(Type.Integer({minimum: 1})),
});
const viewParams = Type.Object({
    ref: Type.String(), page: opt(Type.Integer({minimum: 1})),
    box: opt(Type.Array(Type.Number({minimum: 0, maximum: 1}), {minItems: 4, maxItems: 4})),
    ids: opt(strings), max_px: opt(Type.Integer()),
});

function secondsLeft() {
    const seconds = Math.min(MAX_EXEC_SEC, Math.floor((PHASE_DEADLINE_MS - Date.now()) / 1000));
    if (seconds < 1) throw new Error("Phase time limit reached");
    return seconds;
}

function registerEngineering(pi: ExtensionAPI) {
    let staged: Promise<unknown> | undefined;
    async function invoke(cmd: "inspect" | "view", params: object, signal?: AbortSignal) {
        signal?.throwIfAborted();
        secondsLeft();
        if (!staged) {
            staged = readFile(new URL("./eng_tools.py", import.meta.url))
                .then(buf => relay("write_file", {path: helperPath, content_b64: buf.toString("base64")}))
                .catch(error => { staged = undefined; throw error; });
        }
        await staged;
        signal?.throwIfAborted();
        const argv = ["python3", "-I", helperPath, cmd, engScratch, JSON.stringify(params)];
        const run = await relay("exec", {
            command: `cd ${quote(WORKDIR)} && ${argv.map(quote).join(" ")} 2>/dev/null`,
            timeout_sec: secondsLeft(),
        });
        if (run.timed_out || run.exit_code !== 0 || run.truncated) throw new Error("Engineering helper interrupted");
        return JSON.parse(run.output ?? "{}");
    }
    pi.registerTool({
        name: "eng_inspect", label: "Inspect engineering sources",
        description: "Index files, find cited passages/tables, inspect entity IDs, measure geometry, inspect cells or recalculate a scratch workbook. Coordinates in a/b are JSON strings. PDF scale is metres per point.",
        parameters: inspectParams, executionMode: "sequential",
        async execute(_id, params, signal) {
            const result = await invoke("inspect", params, signal);
            return {content: [{type: "text", text: JSON.stringify(result)}], details: {}};
        },
    });
    pi.registerTool({
        name: "eng_view", label: "View engineering detail",
        description: "Render one PDF page, drawing or image, optionally cropped in normalized display coordinates and labeled by entity IDs.",
        parameters: viewParams, executionMode: "sequential",
        async execute(_id, params, signal) {
            const {path: png, ...meta} = await invoke("view", params, signal);
            const text = {type: "text" as const, text: JSON.stringify(meta)};
            if (!png) return {content: [text], details: {}};
            if (typeof png !== "string" || path.posix.dirname(png) !== engScratch ||
                !/^view_[a-f0-9]{32}\.png$/.test(path.posix.basename(png))) throw new Error("Invalid render path");
            try {
                const r = await relay("read_file", {path: png});
                if (r.truncated || !r.content_b64) throw new Error("Incomplete rendered image");
                return {content: [text, {type: "image", data: r.content_b64, mimeType: "image/png"}], details: {}};
            } finally {
                await relay("exec", {command: `rm -f -- ${quote(png)}`, timeout_sec: 1}).catch(() => {});
            }
        },
    });
}

/**
 * Registers taskbridge-backed read, write, edit, and bash tools on the pi
 * coding agent extension API.
 */
// tslint:disable-next-line:no-default-export
export default function registerTaskTools(pi: ExtensionAPI) {
	if (process.env.TASK_ENABLE_ENG_TOOLS !== "0") registerEngineering(pi);
	// pi saves a long command's output to a local temp file and points the model at it; reads of that file stay local.
	const isLocal = (p: string) => isLocalTemp(p, tmpdir());

	const readOp = async (p: string) => {
		if (isLocal(p)) return readFile(p);
		const r = await relay("read_file", { path: p });
		if (r.truncated) throw new Error(`${p} is ${r.size} bytes, over the 10 MB a read returns; use bash on it`);
		return Buffer.from(r.content_b64 ?? "", "base64");
	};
	const writeOp = async (p: string, content: string) => {
		await relay("write_file", { path: p, content_b64: Buffer.from(content).toString("base64") });
	};
	// No separate access check: readOp and writeOp report a missing or unwritable file, one round trip fewer.
	const access = async () => {};
	// tslint:disable-next-line:no-any
	const register = (tool: any) => pi.registerTool(inTask(tool, WORKDIR));

	register(
		createReadToolDefinition(WORKDIR, {
			operations: {
				readFile: readOp,
				access,
				detectImageMimeType: async (p) => IMAGES[path.extname(p).toLowerCase()] ?? null,
			},
		}),
	);
	if (!READ_ONLY) {
		// The relay's write_file creates missing parent directories.
		register(createWriteToolDefinition(WORKDIR, { operations: { writeFile: writeOp, mkdir: async () => {} } }));
		register(createEditToolDefinition(WORKDIR, { operations: { readFile: readOp, writeFile: writeOp, access } }));
	}
	register(
		createBashToolDefinition(WORKDIR, {
			operations: {
				exec: async (command, cwd, { onData, signal, timeout }) => {
					if (signal?.aborted) throw new Error("aborted");
					// The relay cannot abort a running command when Pi is stopped.
					const remaining = Math.floor((PHASE_DEADLINE_MS - Date.now()) / 1000);
					if (remaining < 1) throw new Error("No time left for a bash call in this phase");
					const limit = execLimit(timeout, Math.min(MAX_EXEC_SEC, remaining));
					const run = relay("exec", { command: `cd ${quote(cwd)} || exit 1\n${command}`, timeout_sec: limit });
					// The relay cannot cancel an exec: an abort stops the wait, and the command runs on to its time limit.
					const abort = new Promise<never>((_, reject) =>
						signal?.addEventListener("abort", () => reject(new Error("aborted")), { once: true }),
					);
					const r = await Promise.race([run, abort]);
					const output = execOutput(r.output ?? "", Boolean(r.truncated));
					if (output.length > INLINE_OUTPUT_LIMIT) {
						const log = path.join(tmpdir(), `pi-bash-${randomBytes(8).toString("hex")}.log`);
						await writeFile(log, output, { flag: "wx", mode: 0o600 });
						const saved = r.truncated ? "Full output received from the relay" : "Full output";
						onData(Buffer.from(
							`${output.slice(0, OUTPUT_EDGE)}\n[Middle omitted]\n${output.slice(-OUTPUT_EDGE)}`
							+ `\n[${saved} saved to ${log}. Use read on this path.]\n`,
						));
					} else if (output) {
						onData(Buffer.from(output));
					}
					if (r.timed_out) throw new Error(`timeout:${limit}`);
					return { exitCode: r.exit_code };
				},
			},
		}),
	);

	pi.on("before_agent_start", (event) => {
		event.systemPromptOptions.cwd = WORKDIR;
	});
}
