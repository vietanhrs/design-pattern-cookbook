package main

import (
	"fmt"
	"sync"
	"time"
)

// Singleton Pattern
// Scenario: Application-wide database connection pool
// Problem: Connection pools are expensive to create (dial, auth, warm-up).
// Multiple goroutines racing to create pools leads to resource exhaustion.
//
// Go idiom: sync.Once — the standard Go way to perform one-time initialization
// that is safe under concurrent access. Unlike double-checked locking in other
// languages, sync.Once is built into the runtime and is both simpler and safer.
//
// Note: Global singletons make testing harder. In real apps, prefer dependency
// injection; use singleton only for truly global, stateless-after-init resources.

// ---------- Pool implementation ----------

// DBPool manages a pool of reusable database connections.
type DBPool struct {
	dsn         string
	maxConns    int
	activeConns int
	mu          sync.Mutex
}

// newDBPool is unexported — callers must go through GetDBPool.
func newDBPool(dsn string, maxConns int) *DBPool {
	fmt.Printf("[init] Dialing %s (max %d connections)...\n", dsn, maxConns)
	// Simulate connection warm-up time (e.g., TCP + TLS + auth handshake).
	time.Sleep(50 * time.Millisecond)
	fmt.Println("[init] Connection pool ready.")
	return &DBPool{dsn: dsn, maxConns: maxConns}
}

// Acquire checks out a connection from the pool.
// Returns a connection ID for tracking; real pools return a net.Conn or *sql.Conn.
func (p *DBPool) Acquire() (int, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.activeConns >= p.maxConns {
		return 0, fmt.Errorf("pool exhausted (%d/%d connections in use)", p.activeConns, p.maxConns)
	}
	p.activeConns++
	return p.activeConns, nil
}

// Release returns a connection to the pool.
func (p *DBPool) Release(id int) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.activeConns > 0 {
		p.activeConns--
	}
}

// Stats returns a human-readable pool snapshot.
func (p *DBPool) Stats() string {
	p.mu.Lock()
	defer p.mu.Unlock()
	return fmt.Sprintf("DBPool[%s] active=%d/%d", p.dsn, p.activeConns, p.maxConns)
}

// ---------- Singleton wiring ----------

var (
	poolInstance *DBPool
	once         sync.Once
)

// GetDBPool returns the application-wide connection pool.
// The first call initialises it with dsn and maxConns; subsequent calls
// ignore those arguments and return the already-created instance.
//
// sync.Once guarantees:
//   - The initialisation function runs exactly once.
//   - All goroutines that call GetDBPool after the first call see the
//     fully initialised pool (happens-before guarantee).
func GetDBPool(dsn string, maxConns int) *DBPool {
	once.Do(func() {
		poolInstance = newDBPool(dsn, maxConns)
	})
	return poolInstance
}

// ---------- Application services ----------

// UserRepository performs database queries through the shared pool.
type UserRepository struct{ pool *DBPool }

func NewUserRepository() *UserRepository {
	// Subsequent calls to GetDBPool are effectively free (just a sync.Once check).
	return &UserRepository{pool: GetDBPool("", 0)}
}

func (r *UserRepository) FindByID(id int) string {
	conn, err := r.pool.Acquire()
	if err != nil {
		return fmt.Sprintf("UserRepository.FindByID(%d): %v", id, err)
	}
	defer r.pool.Release(conn)
	// Simulate query execution.
	time.Sleep(5 * time.Millisecond)
	return fmt.Sprintf("UserRepository: found user %d (conn %d)", id, conn)
}

// OrderRepository shares the same pool — no second initialisation occurs.
type OrderRepository struct{ pool *DBPool }

func NewOrderRepository() *OrderRepository {
	return &OrderRepository{pool: GetDBPool("", 0)}
}

func (r *OrderRepository) FindByUser(userID int) string {
	conn, err := r.pool.Acquire()
	if err != nil {
		return fmt.Sprintf("OrderRepository.FindByUser(%d): %v", userID, err)
	}
	defer r.pool.Release(conn)
	time.Sleep(5 * time.Millisecond)
	return fmt.Sprintf("OrderRepository: found orders for user %d (conn %d)", userID, conn)
}

func main() {
	// Initialise the singleton at application startup.
	pool := GetDBPool("postgres://prod-db.internal:5432/myapp?sslmode=require", 5)
	fmt.Println(pool.Stats())

	// Repositories receive the same pool without knowing how it was created.
	userRepo := NewUserRepository()
	orderRepo := NewOrderRepository()
	fmt.Printf("\nSame pool instance: %v\n", pool == userRepo.pool && userRepo.pool == orderRepo.pool)

	// ---------- Concurrent access stress test ----------
	fmt.Println("\n--- Launching 8 concurrent workers (pool size: 5) ---")
	var wg sync.WaitGroup
	results := make(chan string, 8)

	for i := 1; i <= 8; i++ {
		wg.Add(1)
		go func(workerID int) {
			defer wg.Done()
			// Every goroutine calls GetDBPool independently — only 1 init occurs.
			p := GetDBPool("", 0)
			conn, err := p.Acquire()
			if err != nil {
				results <- fmt.Sprintf("worker %d: %v", workerID, err)
				return
			}
			// Hold the connection briefly to show pool contention.
			time.Sleep(20 * time.Millisecond)
			p.Release(conn)
			results <- fmt.Sprintf("worker %d: completed (conn %d)", workerID, conn)
		}(i)
	}

	// Collect results as they arrive.
	go func() {
		wg.Wait()
		close(results)
	}()
	for r := range results {
		fmt.Println(" ", r)
	}

	fmt.Println("\n" + pool.Stats())
}
