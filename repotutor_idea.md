# RepoTutor
## Turning unfamiliar GitHub repositories into guided, animated learning experiences

## The idea

Software developers often know how to program but still struggle when they encounter a large, unfamiliar codebase. A project may use frameworks, libraries, tools, architectural patterns, and conventions that the developer has never worked with. Understanding it can require days of independently exploring folders, reading documentation, tracing function calls, searching for examples, and asking questions.

This creates a barrier to open-source contribution: someone may be capable of writing code, but the effort required to understand the project can stop them from contributing in the first place.

**RepoTutor is an AI-powered system that turns a GitHub repository into a structured, visual, narrated learning experience.**

A user provides a repository URL. RepoTutor studies the repository, identifies the technologies and concepts used, understands how its components fit together, and creates a guided course that teaches the repository from the perspective of someone who knows basic programming but may not know the project's particular stack.

The result is not merely a summary of the README or a collection of file descriptions. It is a guided walkthrough of the actual software: what it does, why it is structured the way it is, how its technologies are used, how its code works, how information moves through it, and where a new contributor should begin.

The course may be a long-form video—an hour or more when the repository warrants that depth—supported by animated diagrams, highlighted source code, explanations, and chapter-based navigation. The goal is to make a complicated codebase understandable without requiring the learner to discover every important detail alone.

---

## 1. The learner's starting point

RepoTutor assumes that its learner understands general programming fundamentals, such as:

- Variables, data types, conditions, and loops.
- Functions and basic object-oriented programming.
- Basic data structures and algorithms.
- General ideas such as input, output, data, and program execution.

The learner is **not** expected to already know every framework, library, tool, language feature, or architectural pattern used by the repository.

For example, a learner may know Python but have never used FastAPI, SQLAlchemy, Redis, Docker, or Kubernetes. If a repository uses those technologies, RepoTutor should introduce the relevant concepts before relying on them in its explanations.

The system should teach only the parts of a technology that are needed to understand the repository. It should not turn every course into a complete, unrelated course on every framework or tool mentioned in a dependency file.

---

## 2. What the generated learning experience teaches

### A. The purpose and philosophy of the project

Start with the big picture:

- What problem does the software solve?
- Who is it intended for?
- What are its main capabilities?
- Why might its architecture and technology choices make sense?
- What are the major parts of the system?
- How do those parts work together?

The learner should understand what the project is trying to achieve before being taken through individual files and functions.

### B. The repository's structure

Give the learner a guided tour of the actual repository:

- What each important folder is responsible for.
- Which files are entry points.
- Where configuration is stored.
- Where business logic lives.
- Where APIs, models, services, and database code are located.
- Where tests and documentation are kept.
- How the frontend, backend, and other components are organized, when applicable.

Show the real folder tree and focus on relevant parts as they are explained.

### C. The technologies and concepts used

Identify the languages, frameworks, libraries, databases, build tools, and infrastructure technologies that the repository actually uses.

Explain unfamiliar concepts in a learning order that makes sense. For example:

1. Introduce the relevant concept.
2. Explain why the repository needs it.
3. Show where it appears in the code.
4. Explain how the project uses it.
5. Connect it to the next concept.

Explain unfamiliar syntax, language features, APIs, modules, and conventions when they are important to understanding the code.

### D. The architecture and relationships

Help the learner understand the system as a whole:

- How components communicate.
- Which modules depend on other modules.
- How data moves between layers.
- How APIs connect to services and databases.
- How configuration affects execution.
- How external services are integrated.
- How important classes, functions, and modules relate to one another.

Use diagrams and visual relationships rather than relying entirely on spoken descriptions.

### E. Actual code walkthroughs

This is one of the central parts of RepoTutor.

Show real source code from the repository and explain it in context:

- What an important function or class does.
- Why it exists.
- What calls it and what it calls.
- What data it receives and returns.
- Which modules or libraries it depends on.
- How it fits into the larger system.
- Which parts are important to understand before modifying it.

When a function is explained, the video can focus on the actual function in a simulated code editor, highlight the relevant lines, and show related functions or files as the explanation progresses.

### F. Execution and data-flow walkthroughs

Follow meaningful operations through the codebase.

For example, when a user logs in:

1. Show where the request enters the application.
2. Follow the route or controller that receives it.
3. Show the validation and authentication logic.
4. Follow calls into relevant services.
5. Show database interactions.
6. Explain the response returned to the user.

Animate the sequence so the learner can see how execution and data move through the application.

Where static analysis cannot establish exact runtime behaviour, distinguish an inferred relationship from a verified execution path.

### G. Understanding how to contribute

The course should finish by connecting understanding to practical development:

- How to set up and run the project.
- Which configuration is needed.
- How to find and run relevant tests.
- Where a new feature might belong.
- Which modules are safe starting points for exploration.
- How to trace an existing feature before changing it.
- How to make a small change and verify it.
- What a first contribution might look like.

The aim is to move the learner from watching an explanation to confidently exploring and working on the repository.

---

## 3. How the experience is presented

RepoTutor should feel like a carefully prepared technical lesson, not a slideshow of AI-generated paragraphs.

The course can combine:

- A simulated code editor showing real repository source.
- Syntax highlighting and line numbers.
- Animated highlighting, underlining, zooming, and focus transitions.
- Folder-tree walkthroughs.
- Architecture diagrams.
- Function-call and execution-flow diagrams.
- API request and response sequences.
- Database and data-flow visualizations.
- Terminal demonstrations.
- Conceptual animations for difficult technical ideas.
- On-screen labels, explanations, chapter titles, and subtitles.
- Narrated explanations synchronized with the visual material.

The video can be as long as the repository's complexity requires. A small project may need only a short course; a large project may need multiple hours and many chapters.

The course should be divided into chapters so learners can revisit a specific technology, module, function, or execution path without searching through an entire video.

---

## 4. The underlying approach

The system should not ask an LLM to read an entire repository in one prompt and improvise a video.

Instead, it should combine deterministic code analysis, structured repository knowledge, AI explanations, and reusable visual components.

### Step 1 — Obtain and inspect the repository

Given a GitHub URL, retrieve the repository structure and relevant source files. Identify its default branch and pin the analysis to a particular commit so that file references and line numbers remain consistent.

Filter out irrelevant material such as dependency directories, build outputs, caches, binaries, and generated files. Treat secrets and environment files as sensitive and do not include their contents in model prompts.

### Step 2 — Build a repository inventory

Identify:

- Programming languages.
- Frameworks and libraries.
- Dependency manifests.
- Configuration files.
- Entry points.
- Important directories and modules.
- Tests and test frameworks.
- Build and deployment tools.
- Databases and external integrations.

Use actual imports and source usage to support technology claims rather than assuming that every declared dependency is actively used.

### Step 3 — Analyze the source code

Parse source files to identify functions, classes, methods, imports, declarations, and their locations.

Extract relationships such as:

- Which modules import other modules.
- Which functions call other functions, where statically resolvable.
- Which classes inherit from other classes.
- Which components depend on particular libraries.
- Which files appear to be important entry points.

Build structured representations and graphs from these relationships.

Static analysis does not always reveal exact runtime behaviour. Dynamic dispatch, reflection, dependency injection, generated code, and runtime configuration can make some relationships uncertain. The learning experience should communicate that uncertainty honestly.

### Step 4 — Create a repository knowledge base

Organize extracted information into structured records for files, folders, modules, symbols, dependencies, tests, entry points, and architecture components.

Keep references to the original repository, commit, file path, and source line ranges.

This gives the AI a reliable source of context to retrieve while creating each explanation. It also avoids repeatedly sending the entire repository to a model.

### Step 5 — Build the learning sequence

Use AI to turn the repository knowledge into a coherent course.

The AI should determine:

- What the learner needs to know first.
- Which unfamiliar technologies need introduction.
- Which concepts depend on other concepts.
- Which modules are most important.
- Which execution paths best explain the system.
- Which source files and functions deserve detailed walkthroughs.
- How to move from the project overview to implementation details and contribution tasks.

Generate lessons in manageable sections, with each repository-specific explanation grounded in relevant source evidence.

### Step 6 — Convert lessons into structured scenes

Represent each visual explanation as structured scene data.

A scene may describe:
- Scene type.
- Title and learning objective.
- Source file and line range.
- Lines to highlight.
- Explanation text.
- Diagram data.
- Visual focus and transitions.
- Expected duration.

The AI should select and populate reusable scene types. It should not need to invent an entirely new video renderer or arbitrary executable animation code for every explanation.

### Step 7 — Render the course

A video renderer takes the structured scenes and creates the visual presentation.

The renderer handles code display, highlighting, diagrams, transitions, labels, timing, and chapter composition. Audio narration is aligned with the corresponding scenes.

The final course can be rendered as one complete video and as separate chapter videos.

### Step 8 — Validate the learning material

Before publishing the course, check that:

- Every displayed code excerpt exists in the selected repository commit.
- File paths and line ranges are valid.
- Function and class names match the source.
- Explanations are supported by the available evidence.
- Diagrams do not invent unsupported relationships.
- Uncertain static-analysis results are presented as uncertain.
- Chapters, visuals, narration, and generated files are present and usable.

The central principle is that the AI explains the code; it must not fabricate code and present it as the repository's actual implementation.

---

## 5. Existing tools and projects to build upon

RepoTutor should reuse mature open-source tools wherever possible. Its value is in combining them into a coherent repository-learning pipeline, not recreating code parsers, diagramming systems, or video engines.

### Repository understanding and code intelligence

#### DeepWiki
https://deepwiki.com/

A useful reference for AI-generated repository documentation and explanations. Study how it presents repository structure and helps users navigate unfamiliar code.

#### GitDiagram
https://gitdiagram.com/  
https://github.com/ahmedkhaleel2004/gitdiagram

A reference for converting repository structure into architecture visualizations. Its approach can inspire the architecture and component diagrams in RepoTutor.

#### Sourcegraph
https://sourcegraph.com/

A code intelligence and search platform. Useful to study for searching large codebases, locating symbols, and understanding references across files.

#### Tree-sitter
https://tree-sitter.github.io/tree-sitter/

A major building block for source-code parsing across multiple programming languages. It can identify syntax structures such as functions, classes, and declarations.

#### Python AST
https://docs.python.org/3/library/ast.html

Python's built-in abstract syntax tree tools. Useful for deeper Python-specific analysis, including function definitions, classes, imports, and syntax structure.

#### SCIP
https://github.com/sourcegraph/scip

A code intelligence indexing format that can help represent symbol definitions and references.

#### NetworkX
https://networkx.org/

A Python graph library suitable for representing and analyzing module dependencies, function relationships, and other repository structures.

**Suggested combination:** Tree-sitter for multi-language parsing, language-specific analysis such as Python AST where useful, and NetworkX for constructing and analyzing graphs.

### Video and animation generation

#### Remotion
https://www.remotion.dev/  
https://github.com/remotion-dev/remotion

The primary candidate for the video rendering system.

Remotion allows video compositions to be built using React components and data. It is well suited to:
- Animated code editor layouts.
- Typing and highlighting effects.
- Chapter titles and transitions.
- On-screen explanations.
- Diagrams and visual elements.
- Reusable scene templates.
- Programmatic video rendering.

A structured scene can be passed to a reusable React composition, which then renders the required animation.

#### Manim Community Edition
https://www.manim.community/  
https://github.com/ManimCommunity/manim

A Python animation engine particularly useful for explaining abstract technical concepts.

Potential uses include:
- Algorithms and data structures.
- Memory and execution concepts.
- Networking.
- Distributed systems.
- Mathematical or logical explanations.
- More complex conceptual animations.

Manim can be used for selected specialized scenes and incorporated into the larger video. It does not need to render every ordinary code walkthrough.

#### Mermaid.js
https://mermaid.js.org/

A text-based diagramming tool for generating:
- Flowcharts.
- Sequence diagrams.
- Class diagrams.
- Entity relationship diagrams.
- Architecture and process diagrams.

Useful for converting structured repository relationships into visual explanations.

#### Shiki
https://shiki.style/

A syntax-highlighting engine suitable for displaying actual source code in a simulated editor. It can support language-aware highlighting and focused code presentations.

#### Highlight.js
https://highlightjs.org/

An alternative syntax-highlighting library worth comparing with Shiki.

#### FFmpeg
https://ffmpeg.org/

A multimedia processing framework for final video and audio processing, encoding, combining media, and validating rendered outputs.

### Documentation and structured data

#### Pydantic
https://docs.pydantic.dev/

Useful for defining and validating the structured data generated by the AI, including course outlines, lessons, and video scenes.

#### MkDocs
https://www.mkdocs.org/

Could be used to generate a companion documentation or course website from the repository explanations.

#### Doxygen
https://www.doxygen.nl/

A source documentation generator worth considering for extracting existing documentation and code structure from supported languages.

---

## 6. Suggested combination of tools

The following is a proposed division of responsibilities, not a requirement to use every tool in the first version.

| Responsibility | Suggested tools |
|---|---|
| GitHub repository access | GitHub REST API, Git |
| Multi-language syntax parsing | Tree-sitter |
| Python-specific analysis | Python AST |
| Symbol indexing and references | SCIP, Sourcegraph concepts |
| Dependency and call graphs | NetworkX |
| Repository explanations | LLMs through a provider-independent integration |
| Structured lesson and scene data | Pydantic |
| Main video rendering | Remotion |
| Specialized conceptual animations | Manim |
| Architecture and sequence diagrams | Mermaid |
| Code syntax highlighting | Shiki |
| Final media processing | FFmpeg |
| Companion documentation | MkDocs |

A sensible initial technology foundation would be:

- **Backend:** Python and FastAPI.
- **Frontend and video compositions:** React and TypeScript.
- **Parsing:** Tree-sitter, with Python AST for Python-specific analysis.
- **Graphs:** NetworkX.
- **Video:** Remotion.
- **Specialized animation:** Manim.
- **Diagrams:** Mermaid.
- **Code display:** Shiki.
- **Structured data validation:** Pydantic.
- **Media processing:** FFmpeg.
- **Initial storage:** Local files and SQLite.

The architecture can begin as a modular monolith. It does not need microservices, Kubernetes, distributed rendering, or a complex cloud platform to prove the central idea.

---

## 7. Important design principles

### Accuracy over impressive-looking output

The course must be faithful to the actual repository. A polished animation is not useful if it shows the wrong function, invents a dependency, or misrepresents how data flows through the application.

### Teach the project, not the entire technology ecosystem

If a repository uses a large framework, explain the parts that the learner needs to understand this repository. Connect each general concept to its actual use in the codebase.

### Build explanations in a learning order

Do not explain a complex service before introducing the concepts it depends on. The course should progressively build the learner's understanding.

### Use real code, not illustrative substitutes presented as real code

When highlighting a function, show the actual source from the pinned commit. Clearly label any simplified pseudocode or conceptual example.

### Use the right visual for the explanation

A function walkthrough benefits from highlighted source code. A request lifecycle benefits from a sequence diagram. An algorithm or memory concept may benefit from Manim. Avoid using the same visual format for everything.

### Make uncertainty visible

Static analysis can establish many facts, but not all runtime behaviour. Label inferred relationships and avoid claiming that an inferred call graph is a verified execution trace.

### Make long courses navigable

A large repository may require a long course. Chapters, timestamps, transcripts, and source references should make it easy to return to a specific concept or file.

### Connect learning to contribution

The final objective is not simply to make someone watch a video. It is to help them understand enough to explore the repository independently, run it, investigate its tests, and begin making meaningful changes.

---

## 8. The broader vision

RepoTutor can become a bridge between developers who want to contribute and projects that are difficult to understand.

Today, a newcomer often has to piece together an understanding from a README, scattered documentation, source files, issue discussions, tutorials, and trial and error.

RepoTutor brings those learning steps into one guided experience:

**GitHub repository → repository understanding → structured learning path → animated explanations → practical contributor understanding.**

The same underlying analysis can eventually support more than video. It can provide a searchable project guide, interactive architecture diagrams, chapter-linked source references, guided exercises, and a companion documentation site.

The defining idea remains simple:

> Give RepoTutor a GitHub repository, and it teaches a developer how that repository works—from the fundamentals they need, through its architecture and actual source code, to the point where they can begin contributing.

RepoTutor should not replace reading code or experimenting with a project. It should remove the unnecessary friction at the beginning, give newcomers a reliable mental model, and help them spend their time making things rather than spending days merely discovering where to start.
