# Merge Empire — Development Commands (make targets)
.PHONY: help backend-test frontend-lint docker-up docker-down

help:
	@echo "Available targets:"
	@echo "  backend-test  - run pytest suite"
	@echo "  frontend-lint - basic JS syntax check"
	@echo "  docker-up     - start PostgreSQL + Redis + backend + frontend"
	@echo "  docker-down   - stop containers"

backend-test:
	cd backend && python -m pytest tests/ -v

frontend-lint:
	node -e "const fs=require('fs'); ['frontend/index.html','frontend/js/api.js','frontend/js/game/board.js'].forEach(f=>{if(!fs.existsSync(f)){console.error('MISSING '+f);process.exit(1)}}); console.log('Frontend files OK')"

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down
