# Unit Test Generation Guidelines

> **Philosophy**: Tests are first-class production artifacts. They document behavior, prevent regressions, enable fearless refactoring, serve as living documentation, and act as the executable specification of the system. Every test is a contract between intent and implementation.

---

## Guiding Standards & Frameworks

This prompt is built on top of established industry standards and thought leadership:

| Source | Contribution |

|--------|-------------|
| [xUnit Test Patterns](http://xunitpatterns.com/) — Gerard Meszaros | Test doubles taxonomy, fixture patterns, test smells |
| [The Art of Unit Testing](https://www.manning.com/books/the-art-of-unit-testing-third-edition) — Roy Osherove | Naming conventions, trustworthy tests, maintainability |
| [Growing Object-Oriented Software, Guided by Tests](http://www.growing-object-oriented-software.com/) — Freeman & Pryce | London-school TDD, outside-in design |
| [Unit Testing Principles, Practices, and Patterns](https://www.manning.com/books/unit-testing) — Vladimir Khorikov | Classical vs London school, test value analysis |
| [Microsoft Testing Best Practices](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-best-practices) | .NET-specific guidance |
| [ISTQB Foundation Syllabus](https://www.istqb.org/) | Boundary value analysis, equivalence partitioning |
| [Google Testing Blog](https://testing.googleblog.com/) | Test size taxonomy, test reliability engineering |
| [ISO/IEC 25010](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010) | Software quality model, quality characteristics |

---

## Testing Stack

This prompt targets the mainstream .NET testing ecosystem. Adapt to your solution.

### Core Stack
- **Framework**: xUnit (latest stable)
- **Mocking**: Moq
- **Assertions**: Shouldly
- **Time Abstraction**: `TimeProvider` (.NET 8+) or `FakeTimeProvider` from `Microsoft.Extensions.TimeProvider.Testing`
- **Target Framework**: .NET 8+ (LTS recommended)

### Extended Stack (Adopt Progressively)

| Tool | Purpose | When to Adopt |
|------|---------|---------------|
| **Verify (Verify.Xunit)** | Snapshot / approval testing | Complex object structures, serialization contracts |
| **FsCheck** | Property-based / generative testing | Algorithms, parsers, domain invariants |
| **Stryker.NET** | Mutation testing | Validating test suite effectiveness |
| **Bogus** | Structured fake data generation | Replacing hand-rolled test data |
| **Testcontainers** | Containerized integration dependencies | Database, message broker, cache tests |
| **WireMock.Net** | HTTP API simulation | External API integration tests |
| **BenchmarkDotNet** | Micro-benchmarking | Performance-sensitive hot paths |
| **Pact.NET** | Consumer-driven contract testing | Microservice API boundaries |
| **Respawn** | Database state reset | Integration test isolation |
| **AutoFixture** | Anonymous test data generation | Reducing boilerplate Arrange sections |

---

## Table of Contents

1. [Core Principles](#core-principles) — FIRST, DAMP vs DRY, Testing Pyramid, Test Value Analysis
2. [Test Project Structure](#test-project-structure) — Folder layout, configuration, shared utilities
3. [Naming Conventions](#naming-conventions) — Classes, methods, three naming strategies
4. [Test Structure](#test-structure) — AAA pattern, Four-Phase, Guard Assertions
5. [Test Doubles](#test-doubles) — Taxonomy, Mocks, Stubs, Fakes, Spies
6. [Mocking Best Practices](#mocking-best-practices) — Moq patterns, strict vs loose, verification
7. [Shouldly](#shouldly-usage) — Assertion patterns, scopes, custom assertions
8. [Test Data Management](#test-data-management) — Builders, factories, Object Mothers, Bogus
9. [Parameterized Tests](#parameterized-tests) — Theory, InlineData, MemberData, ClassData
10. [Async & Exception Testing](#async-and-exception-testing) — Async patterns, exception verification
11. [Advanced Patterns](#advanced-testing-patterns) — Events, TimeProvider, Retry, Cancellation, Concurrency
12. [xUnit Fixtures](#xunit-test-fixtures) — IClassFixture, ICollectionFixture, IAsyncLifetime
13. [Deterministic Testing](#deterministic-testing) — Eliminating flaky tests
14. [Edge Case & Boundary Testing](#edge-case-and-boundary-testing) — Boundary values, equivalence partitioning, special characters
15. [Test-Driven Development Workflow](#test-driven-development-workflow) — Red-Green-Refactor, outside-in TDD
16. [Behavioral Testing (BDD)](#behavioral-testing-bdd) — Given-When-Then, specification by example
17. [Architecture-Aware Testing](#architecture-aware-testing) — Testing by layer, hexagonal testing
18. [Security Testing Patterns](#security-testing-patterns) — Input validation, injection, authorization
19. [Test Reliability Engineering](#test-reliability-engineering) — Flake detection, quarantine, retries
20. [Test Observability](#test-observability) — Structured output, diagnostics, CI integration
21. [Code Coverage & Mutation Testing](#code-coverage-and-mutation-testing) — Metrics, gates, mutation score
22. [Test Quality Gates](#test-quality-gates) — PR checklists, test smells, review criteria
23. [Anti-Patterns](#anti-patterns) — Comprehensive anti-pattern catalogue
24. [Quick Reference Card](#quick-reference-card) — Cheat sheets

---

## Core Principles

### FIRST Principles

All tests **must** satisfy the FIRST criteria:

| Principle | Description | Violation Example |
|-----------|-------------|-------------------|
| **Fast** | Tests run in milliseconds. Slow tests discourage frequent execution. | Hitting a real database in a unit test |
| **Independent** | Tests share no state and run in any order. | One test creating data another test reads |
| **Repeatable** | Identical results every time, in every environment. | Using `DateTime.Now` or `Guid.NewGuid()` in assertions |
| **Self-validating** | Pass or fail via assertion — no manual log inspection. | Printing to console without asserting |
| **Timely** | Written before or alongside production code, never deferred. | Writing tests a sprint after the feature shipped |

```csharp
// FIRST-compliant test
[Fact]
public void CalculateDiscount_ValidPercentage_ReturnsDiscountedPrice()
{
    // Fast: No I/O, no database
    // Independent: Creates own test data
    // Repeatable: No random values or external dependencies
    // Self-validating: Clear pass/fail assertion

    // Arrange
    var calculator = new PriceCalculator();
    var originalPrice = 100m;
    var discountPercent = 10;

    // Act
    var result = calculator.CalculateDiscount(originalPrice, discountPercent);

    // Assert
    result.ShouldBe(90m);
}
```

### DAMP vs DRY in Tests

> **DAMP** (Descriptive And Meaningful Phrases) trumps **DRY** (Don't Repeat Yourself) in tests.

Tests prioritize **readability over reusability**. Each test tells a complete story without requiring the reader to trace through shared helpers.

```csharp
// DAMP — Clear and self-contained
[Fact]
public void CreateOrder_WithPremiumCustomer_AppliesDiscount()
{
    // Arrange
    var customer = new Customer { Id = "cust-123", Tier = CustomerTier.Premium };
    var order = new Order { CustomerId = customer.Id, Total = 100m };

    // Act
    var result = _sut.CreateOrder(order, customer);

    // Assert
    result.DiscountApplied.ShouldBe(10m);
    result.FinalTotal.ShouldBe(90m);
}

// DRY but unclear — Reader must understand hidden helpers
[Fact]
public void CreateOrder_WithPremiumCustomer_AppliesDiscount()
{
    var (customer, order) = SetupPremiumOrderScenario();
    var result = _sut.CreateOrder(order, customer);
    AssertDiscountApplied(result, 10m);
}
```

**When DRY is acceptable in tests:**
- Shared `Builder` or `ObjectMother` classes (they are declarative, not procedural)
- Common assertion methods that improve readability (e.g., `result.ShouldBeSuccessWithValue(expected)`)
- Fixture setup for expensive resources (database connections, HTTP servers)

### The Testing Pyramid

```
          /\
         /  \         E2E Tests (Few, Slow, Expensive)
        /----\
       /      \       Integration Tests (Some)
      /--------\
     /          \     Unit Tests (Many, Fast, Cheap)
    /------------\
```

| Test Type | Distribution | Execution Time | Scope | Isolation |
|-----------|-------------|----------------|-------|-----------|
| **Unit** | 70–80% | Milliseconds | Single class/method | All dependencies mocked/faked |
| **Integration** | 15–25% | Seconds | Multiple components | Real infra (containers, in-memory) |
| **E2E** | 5–10% | Minutes | Full system | Production-like environment |

### Test Value Analysis (Khorikov's Model)

Not all tests deliver equal value. Maximize the **protection-to-maintenance cost ratio**:

| Quadrant | Protection Against Regressions | Maintenance Cost | Verdict |
|----------|-------------------------------|------------------|---------|
| **High protection, Low cost** | High | Low | Write these first |
| **High protection, High cost** | High | High | Write selectively |
| **Low protection, Low cost** | Low | Low | Avoid — false confidence |
| **Low protection, High cost** | Low | High | Never write these |

**What maximizes protection:**
- Tests on code with complex business logic
- Tests at the boundary of the domain layer
- Tests on code with many collaborators

**What minimizes cost:**
- Tests that verify behavior, not implementation
- Tests using realistic test data patterns
- Tests that don't break on refactoring

---

## Test Project Structure

### Recommended Folder Layout

```
src/
├── {Project.A}/
│   └── {Project.A}.csproj
├── {Project.B}/
│   └── {Project.B}.csproj
tests/
├── {Solution}.TestHelper/                  # Shared test utilities (solution-wide)
│   ├── {Solution}.TestHelper.csproj
│   ├── BaseTests.cs                        # Base class for all test classes
│   ├── TestDataProvider.cs                 # Static factory methods
│   ├── Builders/                           # Shared builder classes
│   ├── Extensions/                         # Custom assertion extensions
│   │   └── LoggerMockExtensions.cs
│   └── Fakes/                              # Reusable fake implementations
│       └── FakeTimeProvider.cs
│
├── {Project.A}.Tests/                      # Tests for Project.A
│   ├── {Project.A}.Tests.csproj
│   ├── GlobalUsings.cs
│   ├── Builders/                           # Project-specific test data builders
│   │   └── OrderBuilder.cs
│   ├── Fakes/                              # Project-specific fakes
│   │   └── FakeEmailService.cs
│   ├── UnitTests/                          # Unit tests
│   │   ├── Services/
│   │   │   └── OrderServiceTests.cs
│   │   └── Validators/
│   │       └── OrderValidatorTests.cs
│   └── IntegrationTests/                   # Integration tests
│       ├── Fixtures/
│       │   └── DatabaseFixture.cs
│       ├── DatabaseTests.cs
│       └── ApiTests.cs
│
└── {Project.B}.Tests/
    └── ...
```

### BaseTests Class

```csharp
/// <summary>
/// Provides shared setup for all test classes in the solution.
/// Inherit to get a pre-configured logger mock and time provider.
/// </summary>
public abstract class BaseTests
{
    protected readonly Mock<ILogger> LoggerMock;
    protected readonly FakeTimeProvider TimeProvider;

    /// <summary>
    /// Fixed reference point for deterministic time-based tests.
    /// Override in derived classes if a different epoch is needed.
    /// </summary>
    protected virtual DateTimeOffset ReferenceTime =>
        new(2024, 6, 15, 12, 0, 0, TimeSpan.Zero);

    protected BaseTests()
    {
        LoggerMock = new Mock<ILogger>();
        TimeProvider = new FakeTimeProvider(ReferenceTime);
    }

    protected static T CreateMock<T>() where T : class => new Mock<T>().Object;
}
```

### TestDataProvider Class

```csharp
/// <summary>
/// Solution-wide factory methods for common test entities.
/// Use when entity is simple; prefer Builders for complex configuration.
/// </summary>
public static class TestDataProvider
{
    public static User CreateValidUser(string? id = null, string? email = null) => new()
    {
        Id = id ?? Guid.NewGuid().ToString(),
        Email = email ?? "test@example.com",
        IsActive = true,
        CreatedAt = DateTime.UtcNow
    };

    public static Order CreateValidOrder(string? customerId = null, int itemCount = 1) => new()
    {
        Id = Guid.NewGuid().ToString(),
        CustomerId = customerId ?? "cust-123",
        Items = Enumerable.Range(1, itemCount)
            .Select(i => new OrderItem { ProductId = $"prod-{i}", Quantity = 1 })
            .ToList(),
        Status = OrderStatus.Pending
    };

    public static IEnumerable<User> CreateUsers(int count) =>
        Enumerable.Range(1, count).Select(i => CreateValidUser($"user-{i}", $"user{i}@test.com"));
}
```

### Project Configuration

```xml
<!-- {Project}.Tests.csproj -->
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>         <!-- Match your solution's TFM -->
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <IsPackable>false</IsPackable>
    <IsTestProject>true</IsTestProject>

    <!-- Recommended quality settings -->
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>
  </PropertyGroup>

  <ItemGroup>
    <!-- Core test infrastructure -->
    <PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.*" />
    <PackageReference Include="xunit" Version="2.*" />
    <PackageReference Include="xunit.runner.visualstudio" Version="2.*" />
    <PackageReference Include="Moq" Version="4.*" />
    <PackageReference Include="Shouldly" Version="4.*" />
    <PackageReference Include="coverlet.collector" Version="6.*" />

    <!-- Analyzers — catch mistakes at build time -->
    <PackageReference Include="Moq.Analyzers" Version="0.*" />

    <!-- Time testing (.NET 8+) -->
    <PackageReference Include="Microsoft.Extensions.TimeProvider.Testing" Version="8.*" />
  </ItemGroup>
</Project>
```

### Global Usings

```csharp
// GlobalUsings.cs
global using Xunit;
global using Moq;
global using Shouldly;
```

---

## Naming Conventions

### Test Class Names

- Format: `{ClassUnderTest}Tests` (e.g., `UserServiceTests`, `OrderProcessorTests`)
- Mirror source namespace: `{ProjectNamespace}.Tests.UnitTests.Services`

### Test Method Names

Choose **one** convention per project and enforce it consistently.

#### Option 1: MethodName_Scenario_ExpectedBehavior (Recommended for most teams)

```
CreateOrder_ValidInput_ReturnsSuccess
ProcessPayment_InsufficientFunds_ThrowsPaymentException
GetUser_NullId_ThrowsArgumentNullException
```

#### Option 2: Given_When_Then (BDD style — ideal for domain-heavy code)

```
Given_CustomerWithExpiredSubscription_When_Renewing_Then_SubscriptionIsExtended
Given_InvalidCredentials_When_Login_Then_ThrowsUnauthorizedException
```

#### Option 3: Should_When (Concise behavioral)

```
Should_ReturnSuccess_When_InputIsValid
Should_ThrowException_When_UserNotFound
```

```csharp
// BDD-style test example
[Fact]
public void Given_NewCustomer_When_PlacingOrder_Then_OrderIsCreated()
{
    // Given (Arrange)
    var customer = TestDataProvider.CreateValidUser();
    _orderServiceMock.Setup(x => x.CreateAsync(It.IsAny<Order>()))
        .ReturnsAsync(true);

    // When (Act)
    var result = _sut.PlaceOrder(customer);

    // Then (Assert)
    result.IsSuccess.ShouldBeTrue();
    result.OrderId.ShouldNotBeEmpty();
}
```

---

## Test Structure

### AAA Pattern (Arrange-Act-Assert)

The **universal** test structure. Every test follows this shape:

```csharp
[Fact]
public void MethodName_Scenario_ExpectedBehavior()
{
    // Arrange — Set up test data and dependencies
    var input = CreateValidInput();
    _mockDependency.Setup(x => x.Method()).Returns(expectedValue);

    // Act — Execute the method under test (single action)
    var result = _sut.MethodUnderTest(input);

    // Assert — Verify the outcome
    result.ShouldBeTrue();
    _mockDependency.Verify(x => x.Method(), Times.Once);
}
```

**Rules:**
- **One Act per test** — If you have two `Act` sections, you need two tests
- **Empty lines** separate each phase visually
- **Comments** (`// Arrange`, `// Act`, `// Assert`) are optional after the team is accustomed

### Four-Phase Test Pattern (Cleanup Required)

```csharp
[Fact]
public void ProcessFile_ValidPath_RemovesFileAfterProcessing()
{
    // Arrange
    var tempFile = Path.GetTempFileName();

    try
    {
        // Act
        _sut.ProcessFile(tempFile);

        // Assert
        File.Exists(tempFile).ShouldBeFalse();
    }
    finally
    {
        // Cleanup
        if (File.Exists(tempFile))
            File.Delete(tempFile);
    }
}
```

### Guard Assertion Pattern

When the test's correctness depends on an assumption about the Arrange phase:

```csharp
[Fact]
public void DeactivateUser_ActiveUser_SetsIsActiveToFalse()
{
    // Arrange
    var user = TestDataProvider.CreateValidUser();

    // Guard — Confirm the precondition holds
    user.IsActive.ShouldBeTrue();

    // Act
    _sut.Deactivate(user);

    // Assert
    user.IsActive.ShouldBeFalse();
}
```

---

## Test Doubles

Use the right double for the right job:

| Type | Purpose | Implementation | When to Use |
|------|---------|----------------|-------------|
| **Dummy** | Fill parameter lists | `null`, empty object | Parameter is required but irrelevant to the test |
| **Stub** | Provide canned answers | `mock.Setup(...).Returns(value)` | Control indirect inputs |
| **Spy** | Record interactions | Custom class that captures calls | When Moq Verify is insufficient |
| **Mock** | Verify expectations | `mock.Verify(x => x.Save(), Times.Once)` | Verify indirect outputs (side effects) |
| **Fake** | Working implementation | In-memory repository, fake clock | When real behavior is needed without real infrastructure |

### When to Use Mocks vs Fakes

```
  Use MOCKS when:                          Use FAKES when:
  ┌──────────────────────────┐             ┌──────────────────────────┐
  │ • Verifying side effects │             │ • Complex query behavior │
  │ • Simple interactions    │             │ • Stateful dependencies  │
  │ • One-off test scenarios │             │ • Shared across tests    │
  │ • External service calls │             │ • Repository patterns    │
  └──────────────────────────┘             └──────────────────────────┘
```

```csharp
// FAKE — Reusable, stateful test implementation
public sealed class FakeUserRepository : IUserRepository
{
    private readonly Dictionary<string, User> _users = new();

    public Task<User?> GetByIdAsync(string id) =>
        Task.FromResult(_users.GetValueOrDefault(id));

    public Task SaveAsync(User user)
    {
        _users[user.Id] = user;
        return Task.CompletedTask;
    }

    public Task<bool> ExistsAsync(string id) =>
        Task.FromResult(_users.ContainsKey(id));

    /// <summary>Seed the fake with initial data for a specific test scenario.</summary>
    public void Seed(params User[] users) =>
        Array.ForEach(users, u => _users[u.Id] = u);
}
```

---

## Mocking Best Practices

### Setup Mocks in Constructor

```csharp
public class MyServiceTests
{
    private readonly MyService _sut;
    private readonly Mock<IDependency> _dependencyMock;
    private readonly Mock<ILogger<MyService>> _loggerMock;

    public MyServiceTests()
    {
        _dependencyMock = new Mock<IDependency>();
        _loggerMock = new Mock<ILogger<MyService>>();

        _sut = new MyService(
            _dependencyMock.Object,
            _loggerMock.Object);
    }
}
```

### Strict vs Loose Mocking

```csharp
// Strict — fails if any unexpected method is called
var strictMock = new Mock<IPaymentService>(MockBehavior.Strict);
strictMock.Setup(x => x.ProcessPayment(It.IsAny<decimal>())).Returns(true);

// Loose (default) — returns default values for unexpected calls
var looseMock = new Mock<IPaymentService>(MockBehavior.Loose);
```

| Use Strict When | Use Loose When |
|----------------|----------------|
| Payment processing, security-critical paths | General business logic |
| Ensuring no unexpected interactions occur | You only care about specific interactions |
| API contract enforcement | Logging, telemetry dependencies |

### Advanced Mock Patterns

```csharp
// Sequential returns — different values on successive calls
_serviceMock.SetupSequence(x => x.GetNextId())
    .Returns("id-1")
    .Returns("id-2")
    .Throws<InvalidOperationException>();

// Capturing arguments for later assertions
var capturedOrders = new List<Order>();
_repositoryMock.Setup(x => x.SaveAsync(Capture.In(capturedOrders)))
    .ReturnsAsync(true);

await _sut.ProcessOrders(orders);

capturedOrders.Count.ShouldBe(3);
capturedOrders.ShouldAllBe(o => o.Status == OrderStatus.Processed);

// Conditional returns based on input
_pricingMock.Setup(x => x.GetPrice(It.Is<Product>(p => p.Category == "Premium")))
    .Returns(99.99m);
_pricingMock.Setup(x => x.GetPrice(It.Is<Product>(p => p.Category == "Standard")))
    .Returns(49.99m);

// Async callback — transform input to output
_serviceMock.Setup(x => x.ProcessAsync(It.IsAny<Request>()))
    .ReturnsAsync((Request req) => new Response { Id = req.Id, Status = "Processed" });
```

### Mocking ILogger

```csharp
/// <summary>
/// Extension method for verifying ILogger calls with Moq.
/// Place in TestHelper/Extensions/LoggerMockExtensions.cs.
/// </summary>
public static class LoggerMockExtensions
{
    public static void VerifyLog<T>(
        this Mock<ILogger<T>> loggerMock,
        LogLevel level,
        string expectedMessage,
        Times times)
    {
        loggerMock.Verify(
            x => x.Log(
                level,
                It.IsAny<EventId>(),
                It.Is<It.IsAnyType>((o, t) => o.ToString()!.Contains(expectedMessage)),
                It.IsAny<Exception?>(),
                It.IsAny<Func<It.IsAnyType, Exception?, string>>()),
            times);
    }
}

// Usage
_loggerMock.VerifyLog(LogLevel.Error, "Failed to process order", Times.Once());
```

### Verification Best Practices

```csharp
// Verify specific calls and ensure nothing unexpected happened
_dependencyMock.Verify(x => x.Save(It.IsAny<Entity>()), Times.Once);
_dependencyMock.VerifyNoOtherCalls();

// Verify call order when sequence matters
var sequence = new MockSequence();
_step1Mock.InSequence(sequence).Setup(x => x.Execute()).Returns(true);
_step2Mock.InSequence(sequence).Setup(x => x.Execute()).Returns(true);
```

**Guidelines:**
- Use `Times.Once`, `Times.Never`, `Times.Exactly(n)` for call count verification
- Verify at the **end** of the test, after result assertions
- Use `VerifyNoOtherCalls()` to catch unintended interactions
- Don't over-verify — only assert on interactions that matter to the behavior

---

## Shouldly Usage

```csharp
// Shouldly (readable, descriptive failure messages, MIT-licensed)
result.ShouldBeTrue();
result.ShouldNotBeNull();
list.Count.ShouldBe(3);

// Avoid raw xUnit assertions — they produce worse failure messages
// Assert.True(result); Assert.NotNull(result);
```

### Common Patterns

```csharp
// Collections
items.Count.ShouldBe(5);
items.ShouldContain(x => x.Id == expectedId);
items.ShouldBeInOrder(SortDirection.Ascending);
items.ShouldAllBe(x => x.IsValid);
items.ShouldHaveSingleItem().Id.ShouldBe(targetId);

// Objects
result.ShouldBeOfType<ExpectedType>();
result.ShouldNotBeSameAs(otherReference);

// Strings
email.ShouldContain("@");
email.ShouldEndWith(".com");
name.ShouldNotBeNullOrWhiteSpace();
json.ShouldMatch(@"""status""\s*:\s*""active""");

// Numbers
price.ShouldBeGreaterThanOrEqualTo(10m);
price.ShouldBeLessThanOrEqualTo(100m);
percentage.ShouldBe(33.33, tolerance: 0.01);

// Dates
timestamp.ShouldBe(expected, tolerance: TimeSpan.FromSeconds(1));
timestamp.ShouldBeGreaterThan(startTime);

// Exceptions
var ex = Should.Throw<InvalidOperationException>(() => action());
ex.Message.ShouldContain("not found");
await Should.ThrowAsync<ArgumentNullException>(asyncAction);
Should.NotThrow(() => action());

// ShouldSatisfyAllConditions — report ALL failures together instead of stopping at the first
order.ShouldSatisfyAllConditions(
    () => order.Id.ShouldNotBeNullOrEmpty(),
    () => order.Status.ShouldBe(OrderStatus.Created),
    () => order.Items.Count.ShouldBe(3),
    () => order.CreatedAt.ShouldBe(referenceTime, tolerance: TimeSpan.FromSeconds(1))
);
```

### Custom Assertion Extensions

For domain-specific assertions that improve readability:

```csharp
public static class ResultAssertionExtensions
{
    public static void ShouldBeSuccess<T>(this Result<T> result)
    {
        result.ShouldSatisfyAllConditions(
            () => result.IsSuccess.ShouldBeTrue(),
            () => result.Error.ShouldBeNull(),
            () => result.Value.ShouldNotBeNull()
        );
    }

    public static void ShouldBeFailureWith(this Result result, string expectedError)
    {
        result.ShouldSatisfyAllConditions(
            () => result.IsSuccess.ShouldBeFalse(),
            () => result.Error.ShouldContain(expectedError)
        );
    }
}

// Usage — reads like a specification
var result = await _sut.CreateOrderAsync(request);
result.ShouldBeSuccess();
```

---

## Test Data Management

### Builder Pattern (Complex Objects)

```csharp
public class UserBuilder
{
    private string _id = Guid.NewGuid().ToString();
    private string _email = "test@example.com";
    private string _name = "Test User";
    private bool _isActive = true;
    private CustomerTier _tier = CustomerTier.Standard;

    public UserBuilder WithId(string id) { _id = id; return this; }
    public UserBuilder WithEmail(string email) { _email = email; return this; }
    public UserBuilder WithName(string name) { _name = name; return this; }
    public UserBuilder AsInactive() { _isActive = false; return this; }
    public UserBuilder AsPremium() { _tier = CustomerTier.Premium; return this; }

    public User Build() => new()
    {
        Id = _id,
        Email = _email,
        Name = _name,
        IsActive = _isActive,
        Tier = _tier
    };

    /// <summary>Implicit conversion to simplify builder usage in expressions.</summary>
    public static implicit operator User(UserBuilder b) => b.Build();
}

// Usage — expressive, intent-revealing
var user = new UserBuilder().WithEmail("john@company.com").AsPremium().Build();
```

### Object Mother Pattern (Named Archetypes)

```csharp
public static class OrderMother
{
    public static Order TypicalPending() => new OrderBuilder()
        .WithItems(3).WithStatus(OrderStatus.Pending).Build();

    public static Order HighValueCompleted() => new OrderBuilder()
        .WithItems(10).WithTotal(5000m).WithStatus(OrderStatus.Completed).Build();

    public static Order ExpiredUnpaid() => new OrderBuilder()
        .WithStatus(OrderStatus.Pending)
        .WithCreatedAt(DateTime.UtcNow.AddDays(-31))
        .Build();
}
```

### Bogus Integration (Structured Fake Data)

```csharp
public static class FakeData
{
    private static readonly Faker<User> UserFaker = new Faker<User>()
        .RuleFor(u => u.Id, f => f.Random.Guid().ToString())
        .RuleFor(u => u.Email, f => f.Internet.Email())
        .RuleFor(u => u.Name, f => f.Name.FullName())
        .RuleFor(u => u.IsActive, true);

    public static User GenerateUser() => UserFaker.Generate();
    public static List<User> GenerateUsers(int count) => UserFaker.Generate(count);
}
```

**Choosing between patterns:**

| Pattern | Best For |
|---------|----------|
| **Static factory** (`TestDataProvider`) | Simple objects, few variations |
| **Builder** | Complex objects with many optional configurations |
| **Object Mother** | Named, semantically meaningful archetypes |
| **Bogus** | Realistic data, large datasets, property-based-style variety |

---

## Parameterized Tests

### InlineData (Simple types)

```csharp
[Theory]
[InlineData(null, false)]
[InlineData("", false)]
[InlineData("valid@email.com", true)]
[InlineData("user@sub.domain.com", true)]
[InlineData("missing-at-sign.com", false)]
public void ValidateEmail_VariousInputs_ReturnsExpectedResult(string? email, bool expected)
{
    var result = _sut.ValidateEmail(email);
    result.ShouldBe(expected);
}
```

### MemberData (Complex types)

```csharp
public static IEnumerable<object[]> OrderValidationCases => new[]
{
    new object[] { new Order { Total = -1 }, false, "Total cannot be negative" },
    new object[] { new Order { Total = 0, Items = new() }, false, "Order must have items" },
    new object[] { new Order { Total = 50, Items = new() { new OrderItem() } }, true, "" },
};

[Theory]
[MemberData(nameof(OrderValidationCases))]
public void ValidateOrder_VariousCases_ReturnsExpectedResult(
    Order order, bool expectedValid, string expectedError)
{
    var result = _sut.Validate(order);

    result.IsValid.ShouldBe(expectedValid);
    if (!expectedValid)
        result.Errors.ShouldContain(expectedError);
}
```

### ClassData (Reusable data sets)

```csharp
public class DiscountTierData : IEnumerable<object[]>
{
    public IEnumerator<object[]> GetEnumerator()
    {
        yield return new object[] { 0m, 0m };
        yield return new object[] { 49.99m, 0m };
        yield return new object[] { 100m, 5m };
        yield return new object[] { 500m, 10m };
        yield return new object[] { 1000m, 15m };
    }

    IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
}

[Theory]
[ClassData(typeof(DiscountTierData))]
public void CalculateDiscount_DifferentTiers_ReturnsCorrectDiscount(
    decimal purchaseAmount, decimal expectedDiscountPercent)
{
    var result = _sut.CalculateDiscount(purchaseAmount);
    result.ShouldBe(expectedDiscountPercent);
}
```

---

## Async and Exception Testing

### Async Tests

```csharp
[Fact]
public async Task GetDataAsync_ValidId_ReturnsData()
{
    // Arrange
    _mockService.Setup(x => x.GetAsync(It.IsAny<string>())).ReturnsAsync(expected);

    // Act
    var result = await _sut.GetDataAsync("123");

    // Assert
    result.ShouldNotBeNull();
}
```

### Exception Testing

```csharp
// Synchronous exception
[Fact]
public void Method_NullInput_ThrowsArgumentNullException()
{
    var ex = Should.Throw<ArgumentNullException>(() => _sut.Method(null!));
    ex.ParamName.ShouldBe("input");
}

// Async exception
[Fact]
public async Task MethodAsync_NotFound_ThrowsNotFoundException()
{
    var ex = await Should.ThrowAsync<NotFoundException>(
        async () => await _sut.GetAsync("invalid-id"));
    ex.Message.ShouldContain("invalid-id");
}

// Exception with inner exception verification
[Fact]
public void Process_ExternalFailure_WrapsAndRethrows()
{
    _externalMock.Setup(x => x.Call()).Throws(new HttpRequestException("timeout"));

    var ex = Should.Throw<ServiceException>(() => _sut.Process());
    ex.InnerException.ShouldBeOfType<HttpRequestException>();
    ex.InnerException!.Message.ShouldContain("timeout");
}
```

---

## Advanced Testing Patterns

### Testing Events

```csharp
[Fact]
public void ProcessOrder_Completed_RaisesOrderCompletedEvent()
{
    // Arrange
    var order = TestDataProvider.CreateValidOrder();
    OrderCompletedEventArgs? raisedArgs = null;
    _sut.OrderCompleted += (sender, args) =>
    {
        sender.ShouldBe(_sut);
        raisedArgs = args;
    };

    // Act
    _sut.ProcessOrder(order);

    // Assert
    raisedArgs.ShouldNotBeNull();
    raisedArgs!.OrderId.ShouldBe(order.Id);
}
```

### Testing with TimeProvider (.NET 8+)

```csharp
public class SubscriptionServiceTests
{
    private readonly FakeTimeProvider _timeProvider;
    private readonly SubscriptionService _sut;

    public SubscriptionServiceTests()
    {
        _timeProvider = new FakeTimeProvider(
            new DateTimeOffset(2024, 6, 15, 12, 0, 0, TimeSpan.Zero));
        _sut = new SubscriptionService(_timeProvider);
    }

    [Fact]
    public void CreateSubscription_SetsStartDateToCurrentTime()
    {
        var subscription = _sut.Create(new CreateSubscriptionRequest());
        subscription.StartDate.ShouldBe(_timeProvider.GetUtcNow());
    }

    [Fact]
    public void CheckExpiry_AfterGracePeriod_MarksAsExpired()
    {
        // Arrange
        var subscription = _sut.Create(new CreateSubscriptionRequest { DurationDays = 30 });

        // Act — Advance time past expiration
        _timeProvider.Advance(TimeSpan.FromDays(31));
        _sut.CheckExpiry(subscription);

        // Assert
        subscription.Status.ShouldBe(SubscriptionStatus.Expired);
    }
}
```

### Testing Retry Logic

```csharp
[Fact]
public async Task ProcessOrder_TransientFailure_RetriesAndSucceeds()
{
    // Arrange
    var callCount = 0;
    _externalServiceMock
        .Setup(x => x.CallAsync(It.IsAny<Request>()))
        .ReturnsAsync(() =>
        {
            callCount++;
            if (callCount < 3)
                throw new HttpRequestException("Transient failure");
            return new Response { Success = true };
        });

    // Act
    var result = await _sut.ProcessOrderWithRetryAsync(order);

    // Assert
    result.Success.ShouldBeTrue();
    callCount.ShouldBe(3, "should have failed twice then succeeded");
}
```

### Testing Cancellation

```csharp
[Fact]
public async Task LongRunningOperation_Cancelled_ThrowsOperationCancelled()
{
    // Arrange
    using var cts = new CancellationTokenSource();
    cts.CancelAfter(TimeSpan.FromMilliseconds(100));

    // Act & Assert
    await Should.ThrowAsync<OperationCanceledException>(
        async () => await _sut.LongRunningOperationAsync(cts.Token));
}
```

### Testing IAsyncEnumerable

```csharp
[Fact]
public async Task GetOrdersAsync_ReturnsAllOrders()
{
    // Arrange
    var expectedOrders = new[] { TestDataProvider.CreateValidOrder(), TestDataProvider.CreateValidOrder() };
    _repositoryMock.Setup(x => x.GetAllAsync())
        .Returns(expectedOrders.ToAsyncEnumerable());

    // Act
    var results = new List<Order>();
    await foreach (var order in _sut.GetOrdersAsync())
    {
        results.Add(order);
    }

    // Assert
    results.ShouldBe(expectedOrders);
}
```

### Testing Private Methods

```csharp
// Don't test private methods directly.
// Test behavior through public API.

// If private logic is complex enough to warrant its own tests,
// that's a signal to extract it into its own class:

public class OrderValidator  // Extracted from OrderService
{
    public ValidationResult Validate(Order order) { /* ... */ }
}

// Now test OrderValidator directly
[Fact]
public void Validate_NegativeTotal_ReturnsFailure()
{
    var validator = new OrderValidator();
    var result = validator.Validate(new Order { Total = -1 });
    result.IsValid.ShouldBeFalse();
}
```

### Concurrent Access Testing

```csharp
[Fact]
public async Task IncrementCounter_ConcurrentCalls_MaintainsConsistency()
{
    // Arrange
    var counter = new ThreadSafeCounter();
    var tasks = Enumerable.Range(0, 1000)
        .Select(_ => Task.Run(() => counter.Increment()));

    // Act
    await Task.WhenAll(tasks);

    // Assert
    counter.Value.ShouldBe(1000);
}
```

### Snapshot / Approval Testing (with Verify)

```csharp
[Fact]
public async Task GetOrderSummary_ReturnsExpectedStructure()
{
    // Arrange
    var order = new OrderBuilder().WithItems(3).AsPremium().Build();

    // Act
    var summary = _sut.GetOrderSummary(order);

    // Assert — Compares against stored snapshot
    await Verify(summary);
}

// First run creates: GetOrderSummary_ReturnsExpectedStructure.verified.txt
// Subsequent runs compare. Differences fail the test with a clear diff.
```

---

## xUnit Test Fixtures

### IClassFixture — Share Setup Across Tests in a Class

Use when setup is expensive and can be shared across all tests in a class:

```csharp
public class DatabaseFixture : IAsyncLifetime
{
    public DbConnection Connection { get; private set; } = null!;

    public async Task InitializeAsync()
    {
        Connection = new SqlConnection("...");
        await Connection.OpenAsync();
    }

    public async Task DisposeAsync()
    {
        await Connection.DisposeAsync();
    }
}

public class UserRepositoryTests : IClassFixture<DatabaseFixture>
{
    private readonly DatabaseFixture _fixture;

    public UserRepositoryTests(DatabaseFixture fixture) => _fixture = fixture;

    [Fact]
    public void GetUser_ValidId_ReturnsUser()
    {
        // Use _fixture.Connection
    }
}
```

### ICollectionFixture — Share Across Multiple Test Classes

```csharp
[CollectionDefinition("Database")]
public class DatabaseCollection : ICollectionFixture<DatabaseFixture> { }

[Collection("Database")]
public class UserRepositoryTests
{
    private readonly DatabaseFixture _fixture;
    public UserRepositoryTests(DatabaseFixture fixture) => _fixture = fixture;
}

[Collection("Database")]
public class OrderRepositoryTests
{
    private readonly DatabaseFixture _fixture;
    public OrderRepositoryTests(DatabaseFixture fixture) => _fixture = fixture;
}
```

### IAsyncLifetime — Async Setup and Teardown

```csharp
public class ExternalServiceTests : IAsyncLifetime
{
    private IServiceClient _client = null!;

    public async Task InitializeAsync()
    {
        _client = await ServiceClient.CreateAsync();
    }

    public async Task DisposeAsync()
    {
        await _client.DisposeAsync();
    }

    [Fact]
    public async Task CallService_ValidRequest_ReturnsResponse()
    {
        var result = await _client.CallAsync();
        result.ShouldNotBeNull();
    }
}
```

---

## Deterministic Testing

### Time-Based Tests

```csharp
// Non-deterministic — will eventually break
var subscription = new Subscription { ExpiryDate = DateTime.Now.AddDays(1) };

// Deterministic — inject a controllable time provider
_timeProviderMock.Setup(x => x.UtcNow).Returns(fixedTime);
var subscription = new Subscription { ExpiryDate = fixedTime.AddDays(1) };
```

### Random Values

```csharp
// Non-deterministic
var id = Guid.NewGuid().ToString();  // Different every run

// Deterministic
var id = "test-user-12345";          // Fixed, predictable

// Seeded random for property-based tests
var random = new Random(42);          // Reproducible sequence
```

### Ordering Dependencies

```csharp
// Bad — Test B depends on Test A creating data
// Good — Each test sets up its own data

[Fact]
public void GetUser_ExistingUser_ReturnsUser()
{
    var user = TestDataProvider.CreateValidUser();
    _repositoryMock.Setup(x => x.GetById(user.Id)).Returns(user);

    var result = _sut.GetUser(user.Id);
    result.ShouldBe(user);
}
```

---

## Edge Case and Boundary Testing

### Boundary Value Analysis

Always test **at**, **just inside**, and **just outside** each boundary:

```csharp
[Theory]
[InlineData(0, false)]      // Below minimum
[InlineData(1, true)]       // At minimum
[InlineData(50, true)]      // Middle
[InlineData(100, true)]     // At maximum
[InlineData(101, false)]    // Above maximum
public void SetPageSize_BoundaryValues_ReturnsExpected(int pageSize, bool isValid)
{
    var result = _sut.SetPageSize(pageSize);
    result.IsValid.ShouldBe(isValid);
}
```

### Equivalence Partitioning

```csharp
[Theory]
[InlineData(0, 0)]           // No purchase
[InlineData(49.99, 0)]       // Below threshold (no discount)
[InlineData(50, 5)]          // At threshold (5%)
[InlineData(100, 5)]         // Standard tier
[InlineData(500, 10)]        // Premium tier (10%)
[InlineData(1000, 15)]       // VIP tier (15%)
public void CalculateDiscount_DifferentTiers_ReturnsCorrectDiscount(
    decimal purchaseAmount, decimal expectedDiscountPercent)
{
    _sut.CalculateDiscount(purchaseAmount).ShouldBe(expectedDiscountPercent);
}
```

### Null, Empty, and Whitespace

```csharp
[Theory]
[InlineData(null)]
[InlineData("")]
[InlineData("   ")]
[InlineData("\t\n")]
public void ValidateName_NullOrWhitespace_ReturnsInvalid(string? name)
{
    var result = _sut.ValidateName(name);
    result.IsValid.ShouldBeFalse();
    result.Errors.ShouldContain("Name is required");
}

[Fact]
public void ProcessItems_EmptyCollection_ReturnsEmptyResult()
{
    _sut.ProcessItems(Array.Empty<Item>()).ShouldBeEmpty();
}

[Fact]
public void ProcessItems_NullCollection_ThrowsArgumentNullException()
{
    var ex = Should.Throw<ArgumentNullException>(() => _sut.ProcessItems(null!));
    ex.ParamName.ShouldBe("items");
}
```

### Unicode and Special Characters

```csharp
[Theory]
[InlineData("John Doe", true)]              // Latin
[InlineData("José García", true)]           // Accented
[InlineData("田中太郎", true)]               // CJK
[InlineData("Müller", true)]                // Umlaut
[InlineData("O'Brien", true)]               // Apostrophe
[InlineData("Mary-Jane", true)]             // Hyphen
[InlineData("🎉", false)]                   // Emoji
[InlineData("<script>alert(1)</script>", false)]  // XSS attempt
[InlineData("'; DROP TABLE users;--", false)]     // SQL injection attempt
public void ValidateName_SpecialCharacters_HandlesCorrectly(string name, bool isValid)
{
    _sut.ValidateName(name).IsValid.ShouldBe(isValid);
}
```

---

## Test-Driven Development Workflow

### Red-Green-Refactor

```
    ┌───────────────────────────────┐
    │          1. RED               │
    │  Write a failing test for     │
    │  the next behavior needed     │
    └──────────────┬────────────────┘
                   │
    ┌──────────────▼────────────────┐
    │          2. GREEN             │
    │  Write the simplest code      │
    │  that makes the test pass     │
    └──────────────┬────────────────┘
                   │
    ┌──────────────▼────────────────┐
    │          3. REFACTOR          │
    │  Improve structure without    │
    │  changing behavior            │
    └──────────────┬────────────────┘
                   │
                   └───────► Repeat
```

**Rules:**
1. Never write production code without a failing test
2. Write only enough test to fail (compilation failures count)
3. Write only enough production code to pass the test
4. Refactor both test and production code in the green state

### Outside-In TDD (London School)

Start from the outermost boundary (API/controller), use mocks to define collaborator contracts, then implement inward:

```csharp
// 1. Start at the API level
[Fact]
public async Task CreateOrder_ValidRequest_Returns201()
{
    _orderServiceMock.Setup(x => x.CreateAsync(It.IsAny<CreateOrderRequest>()))
        .ReturnsAsync(Result.Success(new Order { Id = "order-1" }));

    var response = await _controller.CreateOrder(request);

    response.ShouldBeOfType<CreatedAtRouteResult>();
}

// 2. Then implement the service, mocking the repository
[Fact]
public async Task CreateOrder_ValidRequest_PersistsAndReturnsOrder()
{
    _repositoryMock.Setup(x => x.SaveAsync(It.IsAny<Order>())).ReturnsAsync(true);

    var result = await _sut.CreateAsync(request);

    result.ShouldBeSuccess();
    _repositoryMock.Verify(x => x.SaveAsync(It.IsAny<Order>()), Times.Once);
}

// 3. Then implement the repository (integration test)
```

---

## Behavioral Testing (BDD)

### Specification by Example

```csharp
/// <summary>
/// Specification: Premium customers receive a 10% discount on orders over $50.
/// </summary>
public class PremiumDiscountSpecification
{
    [Fact]
    public void Given_PremiumCustomer_When_OrderOver50_Then_10PercentDiscount()
    {
        // Given
        var customer = new UserBuilder().AsPremium().Build();
        var order = new OrderBuilder().WithTotal(100m).Build();

        // When
        var result = new DiscountCalculator().Calculate(order, customer);

        // Then
        result.DiscountPercent.ShouldBe(10m);
        result.FinalTotal.ShouldBe(90m);
    }

    [Fact]
    public void Given_PremiumCustomer_When_OrderUnder50_Then_NoDiscount()
    {
        var customer = new UserBuilder().AsPremium().Build();
        var order = new OrderBuilder().WithTotal(30m).Build();

        var result = new DiscountCalculator().Calculate(order, customer);

        result.DiscountPercent.ShouldBe(0m);
        result.FinalTotal.ShouldBe(30m);
    }
}
```

---

## Architecture-Aware Testing

### Testing by Architectural Layer

| Layer | What to Test | How to Test |
|-------|-------------|-------------|
| **Domain / Entities** | Business rules, invariants, value objects | Pure unit tests, no mocks |
| **Application / Services** | Orchestration, use case flows | Mock repositories and external services |
| **Infrastructure / Adapters** | Data access, API clients, serialization | Integration tests with containers |
| **Presentation / Controllers** | Request mapping, response shaping, validation | Mock services, test HTTP concerns |

### Domain Layer Testing (Pure, No Mocks)

```csharp
[Fact]
public void Order_AddItem_IncreasesTotalCorrectly()
{
    var order = new Order();
    order.AddItem(new Product("Widget", 10m), quantity: 3);

    order.Total.ShouldBe(30m);
    order.Items.Count.ShouldBe(1);
}

[Fact]
public void Money_Add_DifferentCurrencies_ThrowsCurrencyMismatch()
{
    var usd = Money.Create(10, Currency.USD);
    var eur = Money.Create(10, Currency.EUR);

    Should.Throw<CurrencyMismatchException>(() => usd.Add(eur));
}
```

### Service Layer Testing (Mock Boundaries)

```csharp
[Fact]
public async Task PlaceOrder_ValidOrder_PersistsAndPublishesEvent()
{
    // Arrange
    _repositoryMock.Setup(x => x.SaveAsync(It.IsAny<Order>())).ReturnsAsync(true);
    _eventBusMock.Setup(x => x.PublishAsync(It.IsAny<OrderPlacedEvent>())).Returns(Task.CompletedTask);

    // Act
    var result = await _sut.PlaceOrderAsync(request);

    // Assert
    result.ShouldBeSuccess();
    _repositoryMock.Verify(x => x.SaveAsync(It.IsAny<Order>()), Times.Once);
    _eventBusMock.Verify(x => x.PublishAsync(It.IsAny<OrderPlacedEvent>()), Times.Once);
}
```

---

## Security Testing Patterns

### Input Validation & Injection Prevention

```csharp
[Theory]
[InlineData("'; DROP TABLE Users; --")]          // SQL injection
[InlineData("<script>alert('xss')</script>")]     // XSS
[InlineData("../../../etc/passwd")]               // Path traversal
[InlineData("{{7*7}}")]                           // Template injection
[InlineData("%00")]                               // Null byte injection
public void ValidateInput_MaliciousPayloads_RejectsAll(string input)
{
    var result = _sut.ValidateInput(input);
    result.IsValid.ShouldBeFalse();
}
```

### Authorization Testing

```csharp
[Fact]
public async Task DeleteUser_UnauthorizedCaller_ReturnsForbidden()
{
    _authServiceMock.Setup(x => x.HasPermission(It.IsAny<string>(), "user:delete"))
        .ReturnsAsync(false);

    var result = await _sut.DeleteUserAsync("user-123", callerContext);

    result.ShouldBeOfType<ForbiddenResult>();
}

[Fact]
public async Task GetUser_CannotAccessOtherUsersData_ReturnsForbidden()
{
    var callerContext = new CallerContext { UserId = "user-A" };

    var result = await _sut.GetUserAsync("user-B", callerContext);

    result.ShouldBeOfType<ForbiddenResult>();
}
```

---

## Test Reliability Engineering

### Flake Detection Strategies

| Strategy | Description |
|----------|-------------|
| **Repeat runner** | Run `[Theory]` test 100x in CI to catch intermittent failures |
| **Time-budget tests** | Ensure no test takes > N ms to surface environment sensitivity |
| **Quarantine** | Move consistently flaky tests to a separate trait/filter and track them |
| **Determinism audit** | Periodically grep for `DateTime.Now`, `Guid.NewGuid()`, `Random` in test code |

### Quarantine Pattern

```csharp
[Trait("Category", "Quarantined")]  // Excluded from main CI run
[Trait("Bug", "JIRA-456")]          // Track the investigation
[Fact]
public async Task FlakeyTest_SometimesFails_UnderInvestigation()
{
    // TODO: Investigate timing dependency — see JIRA-456
}
```

Run quarantined tests separately:
```bash
dotnet test --filter "Category!=Quarantined"     # Main CI
dotnet test --filter "Category=Quarantined"       # Flake investigation
```

---

## Test Observability

### Use ITestOutputHelper (Not Console)

```csharp
public class DiagnosticTests
{
    private readonly ITestOutputHelper _output;

    public DiagnosticTests(ITestOutputHelper output) => _output = output;

    [Fact]
    public void ComplexCalculation_ValidInput_ReturnsExpectedResult()
    {
        var input = CreateComplexInput();
        _output.WriteLine($"Input: {JsonSerializer.Serialize(input)}");

        var result = _sut.Calculate(input);
        _output.WriteLine($"Result: {JsonSerializer.Serialize(result)}");

        result.ShouldBe(expected);
    }
}
```

### Test Categorization with Traits

```csharp
[Trait("Category", "Unit")]               // Test type
[Trait("Category", "Integration")]
[Trait("Feature", "OrderManagement")]     // Feature area
[Trait("Priority", "Critical")]           // Business importance
[Trait("Bug", "JIRA-123")]               // Issue tracking reference
```

### CI/CD Integration Commands

```bash
# Run by category
dotnet test --filter "Category=Unit"
dotnet test --filter "Category=Integration"
dotnet test --filter "Feature=OrderManagement&Priority=Critical"

# Run with coverage
dotnet test --collect:"XPlat Code Coverage" --results-directory ./coverage

# Generate HTML report
dotnet tool install -g dotnet-reportgenerator-globaltool
reportgenerator -reports:"**/coverage.cobertura.xml" -targetdir:"coveragereport" -reporttypes:Html

# Run with detailed verbosity for CI logs
dotnet test --logger "console;verbosity=detailed" --logger "trx;LogFileName=results.trx"
```

---

## Code Coverage and Mutation Testing

### Coverage Philosophy: Quality Over Quantity

High coverage with weak assertions is worse than moderate coverage with strong assertions. A test that asserts nothing but executes code inflates coverage without adding protection.

### Coverage Targets

| Metric | Description | Recommended Target |
|--------|-------------|-------------------|
| **Line Coverage** | Lines executed | 80%+ |
| **Branch Coverage** | Decision paths taken | 75%+ |
| **Method Coverage** | Methods called | 90%+ |
| **Mutation Score** | Mutants killed / total mutants | 80%+ |

### What to Test (Priority Order)

1. Business logic and domain rules
2. Edge cases and boundary conditions
3. Error handling paths
4. Public API contracts
5. Data transformations and mappings
6. ~~Auto-generated code~~ (exclude)
7. ~~Simple property accessors~~ (exclude)
8. ~~Framework/infrastructure code~~ (exclude)

### Mutation Testing

Mutation testing validates your test suite by introducing bugs (mutants) and checking if tests catch them:

```bash
# Install Stryker.NET
dotnet tool install -g dotnet-stryker

# Run mutation testing
dotnet stryker --project MyProject.csproj

# Key metrics:
# - Killed mutants = Tests caught the bug (good)
# - Survived mutants = Tests missed the bug (gap in coverage)
# - Mutation score target: 80%+
```

---

## Test Quality Gates

### PR Review Checklist

| # | Check | Verified |
|---|-------|----------|
| 1 | Test names clearly describe scenario and expected behavior | [ ] |
| 2 | Tests are independent — no shared state or ordering dependency | [ ] |
| 3 | Shouldly used (not raw `Assert.*`) | [ ] |
| 4 | Each test verifies one logical concept | [ ] |
| 5 | Tests are self-documenting (DAMP) | [ ] |
| 6 | New production code has corresponding tests | [ ] |
| 7 | Boundary conditions and edge cases are tested | [ ] |
| 8 | Error paths and exception scenarios are covered | [ ] |
| 9 | No magic strings/numbers without explanation | [ ] |
| 10 | No non-deterministic elements (time, random, ordering) | [ ] |
| 11 | ShouldSatisfyAllConditions used when multiple assertions verify one concept | [ ] |
| 12 | Mocks verify only behavior that matters (no over-verification) | [ ] |

### Test Smell Detection

| Smell | Indicator | Fix |
|-------|-----------|-----|
| **Fragile Test** | Breaks with unrelated refactoring | Test behavior, not implementation |
| **The Giant** | 50+ lines, tests multiple things | Split into focused tests |
| **The Mockery** | More mock setup than assertions | Use fakes or rethink design |
| **The Inspector** | Verifies internal implementation details | Assert on observable outputs |
| **The Local Hero** | Only passes on your machine | Remove environment dependencies |
| **The Slow Poke** | > 500ms execution time | Remove I/O, use fakes |
| **The Flickering Test** | Intermittent failures | Remove non-determinism |
| **The Secret Catcher** | `catch {}` swallows exceptions silently | Use Shouldly exception testing |
| **The Loudmouth** | `Console.WriteLine` everywhere | Use `ITestOutputHelper` |
| **Mystery Guest** | Depends on external files | Inline test data or use builders |
| **Eager Test** | Excessive setup for what's being tested | Setup only what the test needs |
| **Conditional Logic** | `if`/`switch` in tests | Split into separate test methods |

---

## Anti-Patterns

```csharp
// The Giant — Tests multiple things at once
[Fact]
public void OrderService_WorksCorrectly()
{
    // Creates order, validates it, processes payment, sends email...
}
// FIX: Split into focused tests
[Fact] public void CreateOrder_ValidInput_ReturnsOrder() { }
[Fact] public void ValidateOrder_InvalidTotal_ReturnsError() { }
[Fact] public void ProcessPayment_ValidOrder_ChargesCard() { }
```

```csharp
// The Inspector — Testing implementation, not behavior
[Fact]
public void CreateOrder_CallsPrivateValidateMethod()
{
    // Testing that a specific private method was invoked
}
// FIX: Test the observable outcome
[Fact]
public void CreateOrder_InvalidInput_ThrowsValidationException()
{
    // Test what the user/caller sees, not how the system does it
}
```

```csharp
// The Mockery — More mock setup than actual test logic
[Fact]
public void ProcessOrder_Valid_Succeeds()
{
    _mock1.Setup(...); _mock2.Setup(...); _mock3.Setup(...);
    _mock4.Setup(...); _mock5.Setup(...); _mock6.Setup(...);
    var result = _sut.Process(order);
    result.ShouldBeTrue();
}
// FIX: If you need 6 mocks
// Refactor the production code or use Fakes for stateful dependencies.
```

---

## Complete Test Class Example

```csharp
[Trait("Category", "Unit")]
[Trait("Feature", "OrderManagement")]
public class OrderServiceTests
{
    private readonly OrderService _sut;
    private readonly Mock<IOrderRepository> _repositoryMock;
    private readonly Mock<ILogger<OrderService>> _loggerMock;
    private readonly FakeTimeProvider _timeProvider;

    public OrderServiceTests()
    {
        _repositoryMock = new Mock<IOrderRepository>();
        _loggerMock = new Mock<ILogger<OrderService>>();
        _timeProvider = new FakeTimeProvider(
            new DateTimeOffset(2024, 6, 15, 12, 0, 0, TimeSpan.Zero));

        _sut = new OrderService(
            _repositoryMock.Object, _timeProvider, _loggerMock.Object);
    }

    [Fact]
    public async Task CreateOrder_ValidInput_PersistsAndReturnsSuccess()
    {
        // Arrange
        var request = new OrderBuilder().WithItems(3).Build();
        _repositoryMock.Setup(x => x.CreateAsync(It.IsAny<Order>()))
            .ReturnsAsync(true);

        // Act
        var result = await _sut.CreateOrderAsync(request);

        // Assert
        result.ShouldSatisfyAllConditions(
            () => result.IsSuccess.ShouldBeTrue(),
            () => result.Order.ShouldNotBeNull()
        );
        _repositoryMock.Verify(x => x.CreateAsync(It.IsAny<Order>()), Times.Once);
    }

    [Fact]
    public async Task CreateOrder_NullRequest_ThrowsArgumentNullException()
    {
        var ex = await Should.ThrowAsync<ArgumentNullException>(
            async () => await _sut.CreateOrderAsync(null!));
        ex.ParamName.ShouldBe("request");
    }

    [Theory]
    [InlineData(0, false)]
    [InlineData(1, true)]
    [InlineData(10, true)]
    public async Task CreateOrder_VariousItemCounts_ReturnsExpectedResult(
        int itemCount, bool expectedSuccess)
    {
        // Arrange
        var request = new OrderBuilder().WithItems(itemCount).Build();
        _repositoryMock.Setup(x => x.CreateAsync(It.IsAny<Order>()))
            .ReturnsAsync(true);

        // Act
        var result = await _sut.CreateOrderAsync(request);

        // Assert
        result.IsSuccess.ShouldBe(expectedSuccess);
    }

    [Fact]
    public async Task CreateOrder_RepositoryFailure_ReturnsFailureResult()
    {
        // Arrange
        var request = new OrderBuilder().WithItems(1).Build();
        _repositoryMock.Setup(x => x.CreateAsync(It.IsAny<Order>()))
            .ReturnsAsync(false);

        // Act
        var result = await _sut.CreateOrderAsync(request);

        // Assert
        result.IsSuccess.ShouldBeFalse();
        result.Error.ShouldContain("Failed to persist");
    }
}
```

---

## Quick Reference Card

### Test Naming Patterns
```
{Method}_{Scenario}_{ExpectedBehavior}
Given_{Precondition}_When_{Action}_Then_{Result}
Should_{Behavior}_When_{Condition}
```

### Essential Shouldly
```csharp
// Values
value.ShouldBe(expected);
value.ShouldBeGreaterThan(0);
value.ShouldBeGreaterThanOrEqualTo(1);
value.ShouldBeLessThanOrEqualTo(100);
value.ShouldBe(3.14, tolerance: 0.01);

// Strings
str.ShouldStartWith("prefix");
str.ShouldContain("substring");
str.ShouldMatch(@"pattern");
str.ShouldNotBeNullOrWhiteSpace();

// Collections
list.Count.ShouldBe(5);
list.ShouldContain(item);
list.ShouldHaveSingleItem().Id.ShouldBe(id);
list.ShouldBeInOrder();
list.ShouldAllBe(x => x.IsValid);

// Objects
obj.ShouldNotBeNull();
obj.ShouldBe(expected);
obj.ShouldBeOfType<ExpectedType>();

// Exceptions
Should.Throw<Exception>(() => action()).Message.ShouldContain("partial");
await Should.ThrowAsync<Exception>(asyncAction);
Should.NotThrow(() => action());

// Booleans
result.ShouldBeTrue();
result.ShouldBeFalse();

// Dates
date.ShouldBe(expected, tolerance: TimeSpan.FromSeconds(1));
date.ShouldBeGreaterThan(startTime);

// Multiple assertions (report all failures)
order.ShouldSatisfyAllConditions(
    () => order.Id.ShouldNotBeNullOrEmpty(),
    () => order.Status.ShouldBe(OrderStatus.Created)
);
```

### Mock Cheat Sheet
```csharp
// Setup
mock.Setup(x => x.Method(It.IsAny<T>())).Returns(value);
mock.Setup(x => x.MethodAsync()).ReturnsAsync(value);
mock.SetupSequence(x => x.Method()).Returns(a).Returns(b);
mock.Setup(x => x.Method(It.Is<T>(t => t.Id == "123"))).Returns(value);
mock.Setup(x => x.Method(Capture.In(list))).Returns(value);

// Verification
mock.Verify(x => x.Method(), Times.Once);
mock.Verify(x => x.Method(), Times.Never);
mock.Verify(x => x.Method(It.Is<T>(t => t.Id == "123")), Times.Exactly(2));
mock.VerifyNoOtherCalls();
```

### Common Test Commands
```bash
dotnet test                                          # Run all tests
dotnet test --filter "Category=Unit"                 # By category
dotnet test --filter "Feature=Orders&Priority=High"  # Multiple traits
dotnet test --filter "FullyQualifiedName~ServiceTests" # By name pattern
dotnet test --collect:"XPlat Code Coverage"          # With coverage
dotnet test --blame-hang-timeout 60s                 # Detect hung tests
```

---

## References

- [xUnit Documentation](https://xunit.net/)
- [Shouldly Documentation](https://docs.shouldly.org/)
- [Moq Quickstart](https://github.com/moq/moq4/wiki/Quickstart)
- [Microsoft Testing Best Practices](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-best-practices)
- [The Art of Unit Testing, 3rd Edition](https://www.manning.com/books/the-art-of-unit-testing-third-edition) — Roy Osherove
- [Unit Testing Principles, Practices, and Patterns](https://www.manning.com/books/unit-testing) — Vladimir Khorikov
- [xUnit Test Patterns](http://xunitpatterns.com/) — Gerard Meszaros
- [Growing Object-Oriented Software, Guided by Tests](http://www.growing-object-oriented-software.com/) — Freeman & Pryce
- [Google Testing Blog](https://testing.googleblog.com/)
- [Stryker.NET Mutation Testing](https://stryker-mutator.io/docs/stryker-net/introduction/)
- [Testcontainers for .NET](https://dotnet.testcontainers.org/)
- [Verify Snapshot Testing](https://github.com/VerifyTests/Verify)
