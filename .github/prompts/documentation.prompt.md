# 📚 Universal Documentation Generation Prompt

> **A generalized, industry-standard documentation template for any .NET solution.**  
> Based on [Arc42](https://arc42.org/), [C4 Model](https://c4model.com/), [Diátaxis](https://diataxis.fr/), and Microsoft documentation standards.

📍 **Location:** This prompt file should be stored in the `prompts/` folder of your solution.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Industry Standards Referenced](#industry-standards-referenced)
- [Master Prompt](#-master-prompt)
- [Documentation Structure](#-documentation-structure-arc42-based)
- [C4 Model Diagram Templates](#-c4-model-diagram-templates)
- [Flowchart Templates](#flowchart-templates)
- [Module-Specific Prompts](#-module-specific-prompts)
- [Quality Checklist](#-documentation-quality-checklist)
- [Usage Instructions](#-usage-instructions)
- [Adding .Docs to Solution](#adding-docs-folder-to-visual-studio-solution)

---

## Overview

This prompt template enables AI-assisted generation of comprehensive, professional documentation for any .NET solution. It follows industry best practices and established documentation frameworks.

### Key Features
- ✅ **Generalized** - Works with any .NET solution
- ✅ **Standards-based** - Arc42, C4 Model, Diátaxis framework
- ✅ **Diagram-first** - Mermaid-based visual documentation
- ✅ **Modular** - Generate specific sections independently
- ✅ **Maintainable** - Documentation as Code approach

---

## Industry Standards Referenced

| Standard | Purpose | Applied To |
|----------|---------|------------|
| [Arc42](https://arc42.org/) | Architecture documentation template | Overall structure |
| [C4 Model](https://c4model.com/) | Software architecture diagrams | System/Container/Component views |
| [Diátaxis](https://diataxis.fr/) | Documentation framework | Content organization |
| [Microsoft Style Guide](https://docs.microsoft.com/style-guide/) | Writing style | All content |
| [Semantic Versioning](https://semver.org/) | Version documentation | Changelog |
| [Keep a Changelog](https://keepachangelog.com/) | Changelog format | CHANGELOG.md |
| [ADR](https://adr.github.io/) | Architecture decisions | Decision records |

---

## 🎯 Master Prompt

Copy and paste this prompt into GitHub Copilot Chat or any AI assistant:

```text
You are a senior software architect and technical writer. Analyze the entire codebase of this .NET solution and create comprehensive documentation following industry best practices.

## STEP 1: Discovery Phase
First, analyze the solution to understand:
1. Run `get_projects_in_solution` to list all projects
2. For each project, run `get_files_in_project` to understand structure
3. Identify the application type (Web API, Azure Functions, Console, Library, etc.)
4. Identify frameworks and libraries used (check .csproj files)
5. Identify external integrations (databases, APIs, message brokers, etc.)
6. Identify architectural patterns (Clean Architecture, N-Tier, Microservices, etc.)

## STEP 2: Documentation Generation

Generate the following documentation files in the `Docs/` folder:

### 2.1 Architecture Documentation (Arc42-based)

**File: Docs/01-INTRODUCTION.md**
- Solution name and purpose
- Business context and stakeholders
- Quality goals (top 3-5 quality attributes)
- Key stakeholders and their concerns

**File: Docs/02-CONSTRAINTS.md**
- Technical constraints (frameworks, platforms, tools)
- Organizational constraints (team structure, processes)
- Conventions (coding standards, naming conventions)

**File: Docs/03-CONTEXT.md**
- System context diagram (C4 Level 1)
- External systems and integrations
- User roles and actors
- Business context boundaries

**File: Docs/04-SOLUTION-STRATEGY.md**
- Technology decisions and rationale
- Architecture pattern selection
- Quality goal achievement approach
- Organizational decisions

**File: Docs/05-BUILDING-BLOCKS.md**
- Container diagram (C4 Level 2)
- Component diagram (C4 Level 3) for each container
- Project/module descriptions
- Responsibility assignments

**File: Docs/06-RUNTIME-VIEW.md**
- Key use case sequence diagrams
- Process flows for critical operations
- Interaction patterns between components

**File: Docs/07-DEPLOYMENT-VIEW.md**
- Infrastructure topology diagram
- Deployment environments (Dev, QA, Staging, Prod)
- Cloud resources and services used
- CI/CD pipeline overview

**File: Docs/08-CROSS-CUTTING.md**
- Security concepts and implementation
- Logging and monitoring approach
- Error handling patterns
- Configuration management

**File: Docs/09-DECISIONS.md** (ADR Format)
- Key architecture decisions
- Context, decision, and consequences
- Status (proposed, accepted, deprecated, superseded)

**File: Docs/10-QUALITY.md**
- Quality tree (ISO 25010 attributes)
- Quality scenarios
- Testing strategy
- Performance benchmarks

**File: Docs/11-RISKS.md**
- Technical risks and mitigations
- Technical debt inventory
- Known issues

**File: Docs/12-GLOSSARY.md**
- Domain terms and definitions
- Acronyms and abbreviations
- Ubiquitous language (DDD)

### 2.2 Developer Documentation (Diátaxis-based)

**File: Docs/GETTING-STARTED.md** (Tutorial)
- Prerequisites with version requirements
- Step-by-step setup instructions
- First run verification
- Common setup issues and solutions

**File: Docs/DEVELOPMENT-GUIDE.md** (How-To)
- Local development workflow
- Adding new features checklist
- Testing guidelines
- Code review process

**File: Docs/API-REFERENCE.md** (Reference)
- Public interfaces documentation
- Method signatures with XML docs
- Request/Response schemas
- Error codes and handling

**File: Docs/DATA-MODELS.md** (Reference)
- Entity relationship diagrams
- DTO documentation
- Database schema (if applicable)
- Data flow diagrams

**File: Docs/CONFIGURATION.md** (Reference)
- All configuration options
- Environment variables
- Secrets management
- Feature flags

**File: Docs/TROUBLESHOOTING.md** (How-To)
- Common errors and solutions
- Debugging techniques
- Log analysis guide
- Support escalation path

### 2.3 Operations Documentation

**File: Docs/DEPLOYMENT.md**
- Deployment prerequisites
- Step-by-step deployment guide
- Rollback procedures
- Health check verification

**File: Docs/RUNBOOK.md**
- Operational procedures
- Incident response playbooks
- Maintenance tasks
- Monitoring and alerting

### 2.4 Project Files

**File: README.md** (Update existing)
- Project badges (build, coverage, version)
- One-paragraph description
- Quick start (5 minutes or less)
- Documentation links table
- Contributing section
- License information

**File: CHANGELOG.md** (Keep a Changelog format)
- Version history
- Added, Changed, Deprecated, Removed, Fixed, Security sections

**File: CONTRIBUTING.md**
- Code of conduct reference
- Development setup
- Pull request process
- Coding standards

## STEP 3: Diagram Standards

Use Mermaid syntax for all diagrams. Follow C4 Model conventions:

### Level 1: System Context
- Show the system as a box in the center
- Show users and external systems around it
- Show relationships with labeled arrows

### Level 2: Container
- Show the major containers (applications, databases, etc.)
- Show how containers communicate
- Include technology choices

### Level 3: Component
- Show components within a container
- Show dependencies between components
- Map to actual code structures

### Level 4: Code (Optional)
- Class diagrams for complex domains
- Sequence diagrams for key flows

## STEP 4: Content Standards

1. **Writing Style**
   - Use active voice
   - Present tense for current behavior
   - Second person ("you") for instructions
   - Keep sentences under 25 words

2. **Code Examples**
   - Include working, tested examples
   - Show both happy path and error handling
   - Use realistic data, not "foo/bar"

3. **Accessibility**
   - Provide alt text for images
   - Use descriptive link text
   - Maintain heading hierarchy

4. **Maintenance**
   - Add "Last Updated" dates
   - Include version applicability
   - Mark deprecated content clearly

## STEP 5: Output Format

- Use Markdown for all files
- Include YAML front matter where beneficial
- Create index file (Docs/INDEX.md) linking all docs
- Ensure all internal links work
- Add navigation breadcrumbs in complex docs
```

---

## 📁 Documentation Structure (Arc42-Based)

```
📁 {SolutionRoot}/
├── 📄 README.md                    # Project overview & quick start
├── 📄 CHANGELOG.md                 # Version history (Keep a Changelog)
├── 📄 CONTRIBUTING.md              # Contribution guidelines
├── 📄 LICENSE                      # License file
│
└── 📁 Docs/
    ├── 📄 INDEX.md                 # Documentation home & navigation
    │
    ├── 📁 architecture/            # Arc42 Architecture Documentation
    │   ├── 📄 01-introduction.md
    │   ├── 📄 02-constraints.md
    │   ├── 📄 03-context.md
    │   ├── 📄 04-solution-strategy.md
    │   ├── 📄 05-building-blocks.md
    │   ├── 📄 06-runtime-view.md
    │   ├── 📄 07-deployment-view.md
    │   ├── 📄 08-cross-cutting.md
    │   ├── 📄 09-decisions.md      # ADRs
    │   ├── 📄 10-quality.md
    │   ├── 📄 11-risks.md
    │   └── 📄 12-glossary.md
    │
    ├── 📁 guides/                  # Developer Guides (Diátaxis)
    │   ├── 📄 getting-started.md   # Tutorial
    │   ├── 📄 development.md       # How-To
    │   ├── 📄 testing.md           # How-To
    │   └── 📄 troubleshooting.md   # How-To
    │
    ├── 📁 reference/               # Reference Documentation
    │   ├── 📄 api-reference.md
    │   ├── 📄 data-models.md
    │   ├── 📄 configuration.md
    │   └── 📄 error-codes.md
    │
    ├── 📁 operations/              # Operations Documentation
    │   ├── 📄 deployment.md
    │   ├── 📄 runbook.md
    │   └── 📄 monitoring.md
    │
    ├── 📁 diagrams/                # Source diagrams (Mermaid/PlantUML)
    │   ├── 📄 c4-context.md
    │   ├── 📄 c4-container.md
    │   ├── 📄 c4-components.md
    │   ├── 📄 sequences.md
    │   └── 📄 flowcharts.md
    │
    └── 📁 images/                  # Exported images (PNG/SVG)
        └── ...
```

---

## 📊 C4 Model Diagram Templates

### Level 1: System Context Diagram

```text
Create a C4 System Context diagram for this solution. Show:
- The system as the central element
- All external users/actors interacting with it
- All external systems it integrates with
- Relationships with labeled arrows describing interactions

Use this Mermaid template:
```

```mermaid
C4Context
    title System Context Diagram - [System Name]

    Person(user, "User Role", "Description of user")
    Person(admin, "Administrator", "Description of admin")

    System(system, "System Name", "Brief description of the system")

    System_Ext(extSystem1, "External System 1", "Description")
    System_Ext(extSystem2, "External System 2", "Description")
    SystemDb_Ext(extDb, "External Database", "Description")

    Rel(user, system, "Uses", "HTTPS")
    Rel(admin, system, "Administers", "HTTPS")
    Rel(system, extSystem1, "Calls API", "REST/HTTPS")
    Rel(system, extSystem2, "Sends messages", "AMQP")
    Rel(system, extDb, "Reads/Writes", "TCP")
```

### Level 2: Container Diagram

```mermaid
C4Container
    title Container Diagram - [System Name]

    Person(user, "User", "Description")

    Container_Boundary(system, "System Name") {
        Container(web, "Web Application", "Technology", "Description")
        Container(api, "API Service", "Technology", "Description")
        Container(worker, "Background Worker", "Technology", "Description")
        ContainerDb(db, "Database", "Technology", "Description")
        ContainerQueue(queue, "Message Queue", "Technology", "Description")
    }

    System_Ext(ext, "External System", "Description")

    Rel(user, web, "Uses", "HTTPS")
    Rel(web, api, "Calls", "REST/HTTPS")
    Rel(api, db, "Reads/Writes", "SQL")
    Rel(api, queue, "Publishes", "AMQP")
    Rel(worker, queue, "Subscribes", "AMQP")
    Rel(worker, ext, "Calls", "REST")
```

### Level 3: Component Diagram

```mermaid
C4Component
    title Component Diagram - [Container Name]

    Container_Boundary(api, "API Container") {
        Component(controller, "Controllers", "ASP.NET Core", "Handles HTTP requests")
        Component(service, "Services", "C#", "Business logic implementation")
        Component(repository, "Repositories", "C#", "Data access abstraction")
        Component(validator, "Validators", "FluentValidation", "Input validation")
    }

    ContainerDb(db, "Database", "SQL Server", "Stores data")

    Rel(controller, validator, "Validates with")
    Rel(controller, service, "Uses")
    Rel(service, repository, "Uses")
    Rel(repository, db, "Reads/Writes")
```

### Sequence Diagram Template

```mermaid
sequenceDiagram
    autonumber

    actor User
    participant API as API Gateway
    participant BL as Business Logic
    participant DB as Database
    participant Ext as External Service

    User->>+API: Request
    API->>API: Validate Request
    API->>+BL: Process Request
    BL->>+DB: Query Data
    DB-->>-BL: Data
    BL->>+Ext: External Call
    Ext-->>-BL: Response
    BL-->>-API: Result
    API-->>-User: Response

    Note over API,BL: Error handling not shown
```

### Flowchart Templates

Use Mermaid `flowchart` syntax for detailed decision-based process flows. Generate flowcharts by analyzing the actual solution code.

#### Discovery Steps

1. **Identify entry points** — Find all triggers, controllers, endpoints, or main methods that initiate processing
2. **Trace core workflows** — Follow each entry point through its service/business logic layer to understand the end-to-end flow
3. **Map decision points** — Identify all branching logic (`if`/`else`, `switch`, validation gates, error handling paths)
4. **Capture external interactions** — Note every call to databases, APIs, message brokers, file systems, or other external services
5. **Identify loops and pagination** — Look for batch processing, retry logic, continuation tokens, or queue re-enqueue patterns

#### What to Document

For each significant workflow discovered, create a flowchart that includes:

| Element | Description |
|---------|-------------|
| **Start/End nodes** | Clearly labeled trigger type (e.g., HTTP request, timer, queue message) and terminal states |
| **Process steps** | Key operations as action nodes — avoid implementation details, focus on *what* happens |
| **Decision gates** | Validation checks, conditional branches, and error conditions as diamond nodes |
| **Error paths** | Show how failures are handled (retry, log, dead-letter, error response) |
| **External calls** | Highlight integrations with external systems (APIs, databases, queues) |
| **Loop boundaries** | Indicate iteration over collections, pagination, or recursive re-queue patterns |

#### Flowchart Categories to Cover

- **End-to-End Pipeline** — One high-level flowchart showing the full processing pipeline from trigger to completion
- **Per-Entry-Point Flows** — Detailed flowcharts for each trigger/endpoint showing step-by-step processing
- **Validation & Business Rules** — Flowcharts for complex validation or rule-evaluation logic
- **Error Handling & Recovery** — Flows showing retry, fallback, and dead-letter processing
- **Conflict/Edge Case Resolution** — Flows for any conflict resolution, compensating transactions, or special-case handling

#### Mermaid Conventions

- Use `flowchart TD` (top-down) for sequential processes
- Use `flowchart LR` (left-right) for pipeline/stage-based flows
- Use rounded rectangles `([...])` for start/end nodes
- Use rectangles `[...]` for process steps
- Use diamonds `{...}` for decision points
- Label all edges with the condition or outcome (e.g., `-- Yes -->`, `-- Error -->`)
- Apply styles to highlight key nodes (triggers, queues, completion states)

#### Example Skeleton

```mermaid
flowchart TD
    A([Trigger Type]) --> B[Step 1: Initial Processing]
    B --> C{Validation Passed?}
    C -- No --> D[Handle Error]
    C -- Yes --> E[Step 2: Core Business Logic]
    E --> F[Step 3: External Service Call]
    F --> G{More Items to Process?}
    G -- Yes --> E
    G -- No --> H([End: Processing Complete])
    D --> I([End: Error State])
```

> **Note:** The above is a structural skeleton only. Replace placeholders with actual workflow steps discovered from the codebase.

---

## 🔧 Module-Specific Prompts

### Generate Architecture Documentation Only

```text
Analyze this .NET solution and create Arc42-based architecture documentation:

1. First, discover the solution structure using get_projects_in_solution
2. Analyze dependencies between projects
3. Identify architectural patterns used

Create only the architecture files:
- Docs/architecture/01-introduction.md through 12-glossary.md

Include C4 diagrams at context, container, and component levels.
```

### Generate API Reference Only

```text
Analyze all public interfaces and APIs in this .NET solution:

1. Find all public interfaces (I*.cs files)
2. Find all controllers (if Web API)
3. Find all DTOs and request/response models

Create Docs/reference/api-reference.md with:
- Interface documentation with method signatures
- Request/Response schemas
- Example usage code
- Error codes and handling
```

### Generate Developer Guide Only

```text
Create a comprehensive developer guide for this .NET solution:

1. Analyze prerequisites from .csproj files (SDK version, dependencies)
2. Find configuration files (appsettings.json, local.settings.json)
3. Identify test projects and testing patterns

Create:
- Docs/guides/getting-started.md (5-minute quick start)
- Docs/guides/development.md (development workflow)
- Docs/guides/testing.md (testing guidelines)
```

### Generate Deployment Documentation Only

```text
Create deployment documentation for this .NET solution:

1. Identify deployment targets (Azure Functions, App Service, Container, etc.)
2. Find infrastructure files (ARM, Bicep, Terraform)
3. Find CI/CD configurations (.github/workflows, azure-pipelines.yml)

Create:
- Docs/operations/deployment.md
- Docs/architecture/07-deployment-view.md
```

### Generate Data Model Documentation Only

```text
Analyze all data models in this .NET solution:

1. Find all DTO classes
2. Find all entity classes
3. Identify database context (EF Core) or client configurations

Create Docs/reference/data-models.md with:
- Class diagrams for related entities
- Entity relationship diagram
- Property documentation with types and constraints
- JSON schema examples
```

### Generate Decision Records (ADR)

```text
Review the codebase and infer architecture decisions:

1. Analyze technology choices (frameworks, libraries)
2. Identify patterns used (Repository, CQRS, etc.)
3. Note any significant design choices

Create Docs/architecture/09-decisions.md with ADRs:
- ADR-001: [Decision Title]
  - Status: Accepted
  - Context: Why was this decision needed?
  - Decision: What was decided?
  - Consequences: What are the implications?
```

### Update README with Project Discovery

```text
Analyze this solution and update README.md following best practices:

1. Discover project structure and purpose
2. Identify key technologies and versions
3. Find any existing documentation

Update README.md with:
- Accurate project badges
- Clear project description
- Quick start section
- Documentation links table
- Project structure tree
- Contributing section
```

---

## ✅ Documentation Quality Checklist

### Completeness

- [ ] **Introduction**: Purpose, scope, and audience defined
- [ ] **Architecture**: All C4 levels documented where applicable
- [ ] **Context**: System boundaries and integrations clear
- [ ] **Components**: All projects/modules documented
- [ ] **Decisions**: Key ADRs recorded
- [ ] **Setup**: Development environment documented
- [ ] **Deployment**: Production deployment documented
- [ ] **API Reference**: All public APIs documented
- [ ] **Data Models**: All entities/DTOs documented

### Quality

- [ ] **Accuracy**: Code matches documentation
- [ ] **Clarity**: No ambiguous language
- [ ] **Consistency**: Terminology used consistently
- [ ] **Completeness**: No TODO or placeholder text
- [ ] **Currency**: Last updated dates present

### Diagrams

- [ ] **Context Diagram**: Shows system boundaries
- [ ] **Container Diagram**: Shows major components
- [ ] **Component Diagrams**: For complex containers
- [ ] **Sequence Diagrams**: For key workflows
- [ ] **Deployment Diagram**: Shows infrastructure
- [ ] **ER Diagram**: For data models

### Accessibility

- [ ] **Navigation**: Clear index and cross-links
- [ ] **Headings**: Proper hierarchy (H1 → H2 → H3)
- [ ] **Code Blocks**: Syntax highlighting enabled
- [ ] **Tables**: Used for structured data
- [ ] **Lists**: Used for sequential/grouped items

### Maintenance

- [ ] **Versioned**: Documentation version matches code
- [ ] **Changelog**: Maintained in CHANGELOG.md
- [ ] **Contributing**: CONTRIBUTING.md exists
- [ ] **Review Process**: Documentation review in PR

---

## 🚀 Usage Instructions

### First-Time Setup

1. **Copy this file** to your solution's `prompts/` folder
2. **Open the solution** in Visual Studio or VS Code
3. **Open GitHub Copilot Chat**
4. **Paste the Master Prompt** from above
5. **Review and iterate** on generated documentation
6. **Add .Docs folder to solution** (see below)

### Generating Specific Sections

1. Use the **Module-Specific Prompts** section
2. Copy the relevant prompt for what you need
3. Paste into Copilot Chat
4. Review output and refine as needed

### Adding Docs Folder to Visual Studio Solution

After generating documentation, add the `Docs/` folder to your Visual Studio solution for easy access. Use the `.Docs` naming convention to match other solution folders (like `.Automations`, `.Solution Items`).

**Option 1: Ask Copilot**
```text
Add the Docs folder and all subfolders to the Visual Studio solution as solution folders with the .Docs naming convention.
```

**Option 2: Manual Steps**
1. Right-click on the solution in Solution Explorer
2. Select **Add** → **New Solution Folder**
3. Name it **".Docs"** (with leading dot for convention)
4. Right-click the .Docs folder → **Add** → **Existing Item**
5. Select `Docs/INDEX.md`
6. Create subfolders (architecture, guides, reference, operations, diagrams)
7. Add files to each subfolder

**Option 3: PowerShell Script**

Run the following PowerShell commands to add Docs folder with subfolders to your `.sln` file:

```powershell
# This adds solution folders for .Docs and its subfolders
# The script modifies the .sln file to include all documentation files
# Solution folder name: ".Docs" (files remain in Docs/ on disk)
# GUIDs used: .Docs={D0C5E8A1-...}, architecture={D0C5E8A2-...}, etc.
```

After adding to the solution, you'll see this structure in Solution Explorer:

```
📁 Solution
├── 📁 .Automations
├── 📁 .Docs                    ← Documentation folder
│   ├── INDEX.md
│   ├── 📁 architecture (12 files)
│   ├── 📁 guides (4 files)
│   ├── 📁 reference (4 files)
│   ├── 📁 operations (3 files)
│   └── 📁 diagrams (4 files)
├── 📁 .Solution Items
├── 📁 Common
├── 📁 Functions
└── 📁 Tests
```

> **Note:** The solution folder is named `.Docs` but the physical folder on disk remains `Docs/`.

### Maintaining Documentation

```text
Review all documentation in the Docs/ folder and:
1. Identify outdated sections based on recent code changes
2. Update diagrams to reflect current architecture
3. Add any new components or integrations
4. Update version numbers and dates
```

### Validating Documentation

```text
Validate the documentation in Docs/ folder:
1. Check all internal links work
2. Verify code examples compile/run
3. Confirm diagrams match current code
4. List any gaps or outdated content
```

---

## 📖 Additional Resources

- [Arc42 Documentation](https://arc42.org/documentation/)
- [C4 Model](https://c4model.com/)
- [Diátaxis Framework](https://diataxis.fr/)
- [Microsoft Writing Style Guide](https://docs.microsoft.com/style-guide/)
- [Mermaid Diagram Syntax](https://mermaid.js.org/intro/)
- [ADR GitHub Organization](https://adr.github.io/)
- [Keep a Changelog](https://keepachangelog.com/)

---

<p align="center">
  <sub>📝 This is a living document. Update it as your documentation practices evolve.</sub>
</p>