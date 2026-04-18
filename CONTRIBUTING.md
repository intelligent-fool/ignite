# Contributing to IGNITE

Thank you for your interest in contributing to IGNITE! This document provides guidelines for contributing.

## Getting Started

### Prerequisites

- Python 3.8 or higher
- Git
- Chrome browser (for Selenium automation)
- Access to test devices/Altiplano (for integration testing)

### Development Setup

```bash
# Clone the repository
git clone https://github.com/nokia/ignite.git
cd ignite

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
venv\Scripts\activate     # Windows

# Install development dependencies
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install
```

## Development Workflow

### Branch Naming

- `feature/` - New features (e.g., `feature/software-upgrade`)
- `bugfix/` - Bug fixes (e.g., `bugfix/login-timeout`)
- `hotfix/` - Critical fixes for production
- `docs/` - Documentation updates

### Code Style

We use **Black** for code formatting and **Flake8** for linting:

```bash
# Format code
black backend/

# Check linting
flake8 backend/

# Type checking
mypy backend/
```

### Commit Messages

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation
- `style`: Formatting (no code change)
- `refactor`: Code restructuring
- `test`: Adding tests
- `chore`: Maintenance tasks

Examples:
```
feat(altiplano): add software upgrade automation
fix(prechecks): handle SSH timeout gracefully
docs(readme): update installation instructions
```

## Project Structure

```
IGNITE/
├── backend/
│   ├── app.py              # Flask application entry point
│   ├── config/             # Application configuration
│   └── modules/            # Core automation modules
│       ├── altiplano.py    # Altiplano UI automation
│       ├── prechecks.py    # Device connectivity checks
│       ├── cli_ops.py      # CLI operations
│       ├── gici.py         # GICI console access
│       └── ...
├── frontend/               # Web UI (HTML/CSS/JS)
├── config/                 # Configuration files
├── deploy/                 # Deployment scripts
├── tests/                  # Test files
└── docs/                   # Documentation
```

## Adding New Features

### 1. Backend Module

Create a new module in `backend/modules/`:

```python
# backend/modules/my_feature.py
import logging

logger = logging.getLogger(__name__)

class MyFeatureManager:
    def __init__(self):
        pass
    
    def do_something(self, param: str) -> dict:
        """
        Description of what this does.
        
        Args:
            param: Parameter description
            
        Returns:
            Dictionary with result
        """
        result = {'success': False}
        try:
            # Implementation
            result['success'] = True
        except Exception as e:
            logger.exception(f"Error: {e}")
            result['error'] = str(e)
        return result
```

### 2. API Endpoint

Add endpoint in `backend/app.py`:

```python
@app.route('/api/my-feature/action', methods=['POST'])
def my_feature_action():
    data = request.get_json()
    manager = MyFeatureManager()
    result = manager.do_something(data.get('param'))
    return jsonify(result)
```

### 3. Frontend Integration

Add UI elements in `frontend/js/app.js`:

```javascript
async function myFeatureAction() {
    const response = await fetch('/api/my-feature/action', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({param: 'value'})
    });
    const result = await response.json();
    // Handle result
}
```

### 4. Update Documentation

- Add to `skill.md` (API documentation)
- Update `README.md` if needed
- Add entry to `CHANGELOG.md`

## Testing

```bash
# Run tests
pytest

# Run with coverage
pytest --cov=backend --cov-report=html

# View coverage report
open htmlcov/index.html
```

### Writing Tests

```python
# tests/test_prechecks.py
import pytest
from backend.modules.prechecks import PrecheckManager

def test_ping_reachable_device():
    manager = PrecheckManager()
    result = manager.check_reachability("127.0.0.1")
    assert result['success'] == True

def test_ping_unreachable_device():
    manager = PrecheckManager()
    result = manager.check_reachability("192.0.2.1")  # TEST-NET, should fail
    assert result['success'] == False
```

## Pull Request Process

1. **Create feature branch** from `main`
2. **Make changes** with clear commits
3. **Run tests** and ensure they pass
4. **Update documentation** as needed
5. **Submit PR** with description of changes
6. **Address review comments**
7. **Merge** after approval

### PR Checklist

- [ ] Code follows project style guidelines
- [ ] Tests added/updated for new functionality
- [ ] Documentation updated
- [ ] CHANGELOG.md updated
- [ ] All tests pass
- [ ] No merge conflicts

## Reporting Issues

When reporting issues, please include:

1. **Description**: Clear description of the problem
2. **Steps to Reproduce**: Exact steps to reproduce
3. **Expected Behavior**: What should happen
4. **Actual Behavior**: What actually happens
5. **Environment**: OS, Python version, browser version
6. **Logs/Screenshots**: Any relevant output

## Questions?

- Open an issue for questions
- Contact: FNBB Chennai Automation Team

Thank you for contributing!
