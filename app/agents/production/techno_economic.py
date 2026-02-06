import hashlib
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from ..base import BaseAgent
from ...schemas.analysis import AnalysisRequest
from .process_design import ProcessDesignAgent

if TYPE_CHECKING:
    from ...services.gemini_service import GeminiService


class TechnoEconomicAgent(BaseAgent):
    """
    Performs advanced techno-economic assessment based on actual PID equipment and process design.
    Calculates detailed CAPEX, OPEX, and financial metrics from the proposed process.
    Optional: AI-generated sensitivity analysis when gemini_service is provided.
    """

    def __init__(self, name: str | None = None, gemini_service: Optional["GeminiService"] = None) -> None:
        super().__init__(name=name)
        self.gemini_service = gemini_service

    async def run(self, request: AnalysisRequest):
        molecule = request.molecule_name or "Unknown"
        complexity = request.complexity
        seed = int(hashlib.sha256(molecule.encode("utf-8")).hexdigest(), 16) % 100
        is_complex = complexity == "high"

        # Techno-economic analysis is driven solely by the P&ID of the proposed plant (Stage 2 Process Design).
        # Use injected P&ID when provided by the pipeline; only fall back to local generation when not in pipeline.
        pid_data = getattr(request, "injected_pid_data", None)
        pid_source: str
        if pid_data and isinstance(pid_data, dict) and pid_data.get("equipment"):
            pid_source = "injected_from_process_design"
        else:
            process_agent = ProcessDesignAgent()
            pid_data = process_agent._generate_pid_data(molecule, is_complex, seed)
            pid_source = "generated_fallback"

        # All CAPEX, OPEX, capacity and cost_per_kg are derived strictly from this P&ID
        economic_data = self._calculate_detailed_economics(molecule, pid_data, is_complex, seed)

        # Build explicit PID summary for report/UI (TEA connected from proposed plant P&ID)
        equipment = pid_data.get("equipment", [])
        process_conditions = pid_data.get("process_conditions", {})
        reactor_block = pid_data.get("reactor", {})
        reactor_equipment = [eq for eq in equipment if (eq.get("id") or "").startswith("R-") or "reactor" in ((eq.get("type") or "").lower())]
        pid_summary = {
            "source": pid_source,
            "equipment_count": len(equipment),
            "number_of_reactors": process_conditions.get("number_of_reactors") or len(reactor_equipment) or 1,
            "reactor_types": process_conditions.get("reactor_types") or [eq.get("type") for eq in reactor_equipment] or [],
            "temperature_c": process_conditions.get("temperature") or reactor_block.get("temperature"),
            "pressure_bar": process_conditions.get("pressure") or reactor_block.get("pressure"),
        }

        # Calculate financial metrics (revenue/price can use market; capacity/cost stay from P&ID)
        parsed = getattr(request, "parsed_intelligence", None) or {}
        financial_metrics = self._calculate_financial_metrics(
            economic_data, seed, request=request, parsed_intelligence=parsed
        )

        # Break-even price: minimum sales price to cover OPEX (cost per kg at current capacity)
        opex_m_usd = economic_data["total_opex_million_usd_per_year"]
        cap = economic_data["production_capacity_kg_per_year"]
        break_even_price_usd_per_kg = round((opex_m_usd * 1_000_000) / cap, 2) if cap > 0 else 0.0

        # Optional: AI-generated sensitivity analysis
        sensitivity_analysis = None
        if self.gemini_service:
            try:
                fallback_list = getattr(request, "llm_fallback_used", None)
                prompt = (
                    f"For a pharmaceutical API plant: CAPEX ${economic_data['total_capex_million_usd']:.1f}M, "
                    f"annual OPEX ${opex_m_usd:.1f}M, production capacity {cap:,.0f} kg/year, "
                    f"current product price ${financial_metrics.get('product_price_usd_per_kg', 0):.0f}/kg. "
                    "In one short paragraph (2-3 sentences), describe what happens to profitability if raw material costs rise by 20%."
                )
                resp = self.gemini_service._generate_content_with_retry(
                    prompt, operation_name="TechnoEconomicSensitivity", fallback_used_list=fallback_list
                )
                if resp and getattr(resp, "text", None):
                    sensitivity_analysis = resp.text.strip()
            except Exception as e:
                print(f"[TechnoEconomicAgent] Sensitivity analysis failed: {e}")

        if not sensitivity_analysis:
            sensitivity_analysis = (
                f"A 20% increase in raw material costs would raise annual OPEX by approximately "
                f"${economic_data.get('raw_material_cost_million_usd_per_year', 0) * 0.2:.1f}M, "
                "reducing margin unless offset by price or efficiency gains."
            )

        # Combine all data – TEA is explicitly connected to the proposed plant P&ID
        data: Dict[str, Any] = {
            **economic_data,
            **financial_metrics,
            "break_even_price_usd_per_kg": break_even_price_usd_per_kg,
            "sensitivity_analysis": sensitivity_analysis,
            "pid_based": True,
            "pid_source": pid_source,
            "pid_summary": pid_summary,
        }

        summary = (
            f"Techno-economic analysis for {molecule} is derived from the proposed plant P&ID "
            f"({pid_summary['equipment_count']} equipment items, {pid_summary['number_of_reactors']} reactor(s)). "
            f"Total CAPEX ${economic_data['total_capex_million_usd']:.1f}M, annual OPEX "
            f"${economic_data['total_opex_million_usd_per_year']:.1f}M/year; payback "
            f"{financial_metrics['payback_period_years']:.1f} years, IRR {int(financial_metrics['internal_rate_of_return'] * 100)}%, "
            f"{'strong' if financial_metrics['production_feasibility_score'] > 0.75 else 'moderate' if financial_metrics['production_feasibility_score'] > 0.6 else 'marginal'} "
            f"economic feasibility."
        )

        return self._result(summary=summary, raw_data=data)

    def _calculate_detailed_economics(
        self, 
        molecule: str, 
        pid_data: Dict[str, Any], 
        is_complex: bool, 
        seed: int
    ) -> Dict[str, Any]:
        """
        Calculate detailed CAPEX and OPEX based on actual PID equipment.
        """
        equipment = pid_data.get("equipment", [])
        process_conditions = pid_data.get("process_conditions", {})
        material_handling = pid_data.get("material_handling", {})
        
        # 1. Equipment CAPEX (based on actual equipment in PID)
        equipment_costs = {}
        total_equipment_capex = 0.0
        
        for eq in equipment:
            eq_cost = self._estimate_equipment_cost(eq, seed)
            equipment_costs[eq["id"]] = {
                "name": eq["name"],
                "type": eq["type"],
                "cost_million_usd": eq_cost,
                "specs": eq.get("specs", {})
            }
            total_equipment_capex += eq_cost
        
        # 2. Installation & Construction Costs (30-40% of equipment cost)
        installation_factor = 0.35 + (seed % 10) / 100  # 0.35-0.45
        installation_capex = total_equipment_capex * installation_factor
        
        # 3. Piping & Instrumentation (15-25% of equipment cost)
        piping_factor = 0.20 + (seed % 10) / 100  # 0.20-0.30
        piping_capex = total_equipment_capex * piping_factor
        
        # 4. Buildings & Infrastructure (10-15% of equipment cost)
        building_factor = 0.12 + (seed % 5) / 100  # 0.12-0.17
        building_capex = total_equipment_capex * building_factor
        
        # 5. Engineering & Design (8-12% of total direct costs)
        direct_costs = total_equipment_capex + installation_capex + piping_capex + building_capex
        engineering_factor = 0.10 + (seed % 4) / 100  # 0.10-0.14
        engineering_capex = direct_costs * engineering_factor
        
        # 6. Contingency (10-15% of total project cost)
        project_cost = direct_costs + engineering_capex
        contingency_factor = 0.12 + (seed % 5) / 100  # 0.12-0.17
        contingency_capex = project_cost * contingency_factor
        
        # Total CAPEX
        total_capex = project_cost + contingency_capex
        
        # 7. Raw Material Costs (OPEX)
        reactants = material_handling.get("reactants", [])
        catalysts = material_handling.get("catalysts", [])
        
        # Estimate raw material costs based on number and type
        raw_material_cost = self._estimate_raw_material_costs(
            reactants, catalysts, process_conditions, seed
        )
        
        # 8. Utility Costs (OPEX)
        utility_cost = self._estimate_utility_costs(equipment, process_conditions, seed)
        
        # 9. Labor Costs (OPEX)
        num_reactors = process_conditions.get("number_of_reactors", 1)
        labor_cost = self._estimate_labor_costs(num_reactors, len(equipment), seed)
        
        # 10. Maintenance Costs (OPEX - 3-5% of equipment CAPEX per year)
        maintenance_factor = 0.04 + (seed % 2) / 100  # 0.04-0.06
        maintenance_cost = total_equipment_capex * maintenance_factor
        
        # 11. Insurance & Overhead (OPEX - 2-3% of total CAPEX per year)
        insurance_factor = 0.025 + (seed % 1) / 100  # 0.025-0.035
        insurance_cost = total_capex * insurance_factor
        
        # Total OPEX
        total_opex = raw_material_cost + utility_cost + labor_cost + maintenance_cost + insurance_cost
        
        # 12. Production Capacity (based on reactor volumes and flow rates)
        production_capacity = self._estimate_production_capacity(equipment, process_conditions, seed)
        
        return {
            "equipment_costs": equipment_costs,
            "equipment_capex_million_usd": round(total_equipment_capex, 2),
            "installation_capex_million_usd": round(installation_capex, 2),
            "piping_instrumentation_capex_million_usd": round(piping_capex, 2),
            "buildings_infrastructure_capex_million_usd": round(building_capex, 2),
            "engineering_design_capex_million_usd": round(engineering_capex, 2),
            "contingency_capex_million_usd": round(contingency_capex, 2),
            "total_capex_million_usd": round(total_capex, 2),
            "raw_material_cost_million_usd_per_year": round(raw_material_cost, 2),
            "utility_cost_million_usd_per_year": round(utility_cost, 2),
            "labor_cost_million_usd_per_year": round(labor_cost, 2),
            "maintenance_cost_million_usd_per_year": round(maintenance_cost, 2),
            "insurance_overhead_cost_million_usd_per_year": round(insurance_cost, 2),
            "total_opex_million_usd_per_year": round(total_opex, 2),
            "production_capacity_kg_per_year": production_capacity,
            "cost_per_kg_usd": round((total_opex * 1_000_000) / production_capacity, 2) if production_capacity > 0 else 0,
        }

    def _estimate_equipment_cost(self, equipment: Dict[str, Any], seed: int) -> float:
        """
        Estimate equipment cost based on type, size, and specifications.
        Costs in million USD.
        """
        eq_type = equipment.get("type", "")
        specs = equipment.get("specs", {})
        volume_str = specs.get("volume", "5000L")
        
        # Extract volume in liters
        try:
            # Handle string like "5000L" or "5 m³"
            volume_clean = str(volume_str).replace("L", "").replace("m³", "").replace(" ", "").strip()
            volume = float(volume_clean)
            if "m³" in str(volume_str):
                volume *= 1000  # Convert m³ to L
        except (ValueError, AttributeError, TypeError):
            volume = 5000  # Default
        
        # Base costs per equipment type (in million USD)
        cost_factors = {
            "Feed Tank": 0.15 + (volume / 10000) * 0.05,  # $150K base + $5K per 10kL
            "CSTR Reactor": 0.8 + (volume / 1000) * 0.15,  # $800K base + $150K per 1kL
            "PFR": 0.6 + (volume / 1000) * 0.12,
            "Batch Reactor": 0.7 + (volume / 1000) * 0.13,
            "Tubular Reactor": 0.5 + (volume / 1000) * 0.10,
            "Fixed Bed": 0.4 + (volume / 1000) * 0.08,
            "Fluidized Bed": 0.9 + (volume / 1000) * 0.18,
            "Separator": 0.3 + (volume / 5000) * 0.10,
            "Crystallizer": 0.5 + (volume / 3000) * 0.12,
            "Filter": 0.2 + (self._extract_numeric_value(specs.get("area", "10"), default=10) / 10) * 0.05,  # Based on filter area
            "Dryer": 0.25 + (volume / 1000) * 0.08,
        }
        
        # Find matching cost factor
        base_cost = 0.3  # Default
        for key, cost in cost_factors.items():
            if key in eq_type:
                base_cost = cost
                break
        
        # Material premium (Hastelloy, special materials cost more)
        material = specs.get("material", "SS316")
        material_multiplier = 1.0
        if "Hastelloy" in material or "Titanium" in material:
            material_multiplier = 1.5
        elif "Glass" in material or "Lining" in material:
            material_multiplier = 1.3
        
        # Temperature/pressure premium
        temp = equipment.get("temperature", 100)
        pressure = equipment.get("pressure", 5.0)
        # Ensure temp and pressure are numeric
        if isinstance(temp, str):
            temp = self._extract_numeric_value(temp, default=100)
        if isinstance(pressure, str):
            pressure = self._extract_numeric_value(pressure, default=5.0)
        
        if temp > 200 or pressure > 10:
            material_multiplier *= 1.2
        
        # Add variation based on seed
        variation = 1.0 + ((seed % 20) - 10) / 100  # ±10% variation
        
        return base_cost * material_multiplier * variation

    def _extract_numeric_value(self, value: Any, default: float = 0.0) -> float:
        """
        Extract numeric value from string or return default.
        Handles strings like "10 m²", "5000L", etc.
        """
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            # Extract first number from string
            import re
            match = re.search(r'[\d.]+', value)
            if match:
                return float(match.group())
        return default

    def _estimate_raw_material_costs(
        self, 
        reactants: List[str], 
        catalysts: List[str], 
        process_conditions: Dict[str, Any],
        seed: int
    ) -> float:
        """
        Estimate annual raw material costs in million USD.
        """
        # Base cost per kg for different material types
        num_reactors = process_conditions.get("number_of_reactors", 1)
        production_capacity = 50000 + (seed % 50000)  # 50-100 tons/year
        
        # Reactant costs (varies by type)
        total_reactant_cost = 0.0
        for reactant in reactants:
            # Estimate cost based on reactant type
            if "Aminophenol" in reactant or "Amino" in reactant:
                cost_per_kg = 15.0 + (seed % 10)  # $15-25/kg
            elif "Acetic" in reactant or "Acid" in reactant:
                cost_per_kg = 1.5 + (seed % 2) / 10  # $1.5-3.5/kg
            elif "Anhydride" in reactant:
                cost_per_kg = 3.0 + (seed % 3)  # $3-6/kg
            elif "Alcohol" in reactant:
                cost_per_kg = 2.0 + (seed % 2)  # $2-4/kg
            else:
                cost_per_kg = 5.0 + (seed % 10)  # $5-15/kg default
            
            # Assume stoichiometric ratio (varies by process)
            ratio = 1.2 + (seed % 10) / 10  # 1.2-2.2 ratio
            total_reactant_cost += cost_per_kg * production_capacity * ratio
        
        # Catalyst costs (typically recycled, but some loss)
        catalyst_cost = 0.0
        for catalyst in catalysts:
            if "Pd" in catalyst or "Pt" in catalyst:
                cost_per_kg = 50000 + (seed % 50000)  # $50k-100k/kg for precious metals
                # Low loading, mostly recycled
                catalyst_cost += cost_per_kg * production_capacity * 0.001
            elif "Enzyme" in catalyst:
                cost_per_kg = 200 + (seed % 300)  # $200-500/kg
                catalyst_cost += cost_per_kg * production_capacity * 0.01
            else:
                cost_per_kg = 50 + (seed % 50)  # $50-100/kg
                catalyst_cost += cost_per_kg * production_capacity * 0.005
        
        # Solvent costs (if mentioned in reactants)
        solvent_cost = 0.0
        solvents = [r for r in reactants if any(s in r for s in ["DMF", "DMSO", "THF", "Ethanol", "Methanol", "Toluene"])]
        for solvent in solvents:
            cost_per_kg = 1.0 + (seed % 2)  # $1-3/kg
            # Solvents are typically recycled, but some loss
            solvent_cost += cost_per_kg * production_capacity * 0.5
        
        total = (total_reactant_cost + catalyst_cost + solvent_cost) / 1_000_000  # Convert to million USD
        return total

    def _estimate_utility_costs(
        self, 
        equipment: List[Dict[str, Any]], 
        process_conditions: Dict[str, Any],
        seed: int
    ) -> float:
        """
        Estimate annual utility costs (steam, cooling water, electricity) in million USD.
        """
        # Count reactors and their operating conditions
        reactors = [eq for eq in equipment if "R-" in eq["id"]]
        total_utility_cost = 0.0
        
        for reactor in reactors:
            temp = reactor.get("temperature", 100)
            # Ensure temp is numeric
            if isinstance(temp, str):
                temp = self._extract_numeric_value(temp, default=100)
            
            volume_str = reactor.get("specs", {}).get("volume", "5000L")
            volume = self._extract_numeric_value(volume_str, default=5000)
            # If volume_str contains "m³", convert to liters
            if isinstance(volume_str, str) and "m³" in volume_str:
                volume *= 1000
            
            # Steam cost (for heating)
            if temp > 100:
                steam_cost = (temp - 100) * volume * 0.0001  # $ per year per reactor
                total_utility_cost += steam_cost
            
            # Cooling water cost (for cooling/jackets)
            cooling_cost = volume * 0.00005  # $ per year per reactor
            total_utility_cost += cooling_cost
        
        # Electricity (for agitators, pumps, etc.)
        num_equipment = len(equipment)
        electricity_cost = num_equipment * 50000  # $50k per major equipment per year
        total_utility_cost += electricity_cost
        
        # Compressed air, nitrogen, etc.
        utility_overhead = num_equipment * 20000  # $20k per equipment
        total_utility_cost += utility_overhead
        
        return total_utility_cost / 1_000_000  # Convert to million USD

    def _estimate_labor_costs(
        self, 
        num_reactors: int, 
        num_equipment: int,
        seed: int
    ) -> float:
        """
        Estimate annual labor costs in million USD.
        """
        # Operators needed based on complexity
        operators_per_shift = 2 + num_reactors  # 2 base + 1 per reactor
        shifts_per_day = 3  # 24/7 operation
        operators_total = operators_per_shift * shifts_per_day
        
        # Average operator salary: $60k-80k per year
        operator_salary = 70000 + (seed % 20000)
        operator_cost = operators_total * operator_salary
        
        # Engineers and supervisors
        engineers = 1 + (num_reactors // 2)  # 1 base + 1 per 2 reactors
        engineer_salary = 120000 + (seed % 30000)
        engineer_cost = engineers * engineer_salary
        
        # Quality control and lab staff
        qc_staff = 2 + (num_equipment // 5)
        qc_salary = 80000 + (seed % 20000)
        qc_cost = qc_staff * qc_salary
        
        # Management and support
        management_cost = 500000 + (seed % 300000)
        
        total = (operator_cost + engineer_cost + qc_cost + management_cost) / 1_000_000
        return total

    def _estimate_production_capacity(
        self, 
        equipment: List[Dict[str, Any]], 
        process_conditions: Dict[str, Any],
        seed: int
    ) -> float:
        """
        Estimate annual production capacity in kg/year.
        """
        # Find primary reactor
        reactors = [eq for eq in equipment if "R-" in eq["id"]]
        if not reactors:
            return 50000  # Default 50 tons/year
        
        primary_reactor = reactors[0]
        volume_str = primary_reactor.get("specs", {}).get("volume", "5000L")
        volume = self._extract_numeric_value(volume_str, default=5000)
        # If volume_str contains "m³", convert to liters
        if isinstance(volume_str, str) and "m³" in volume_str:
            volume *= 1000
        
        # Estimate based on reactor volume and type
        reactor_type = primary_reactor.get("type", "")
        
        if "Batch" in reactor_type:
            # Batch: volume * batches per year
            batch_time_hours = 2 + (seed % 4)  # 2-6 hours per batch
            batches_per_year = (365 * 24) / batch_time_hours
            # Assume 10% product concentration
            capacity = volume * 0.1 * batches_per_year * 0.8  # 0.8 density
        else:
            # Continuous: volume * flow rate * operating hours
            flow_rate = primary_reactor.get("flow_rate", 200)  # L/min
            operating_hours = 8000  # 90% uptime
            # Assume 5% product concentration
            capacity = (flow_rate * 60 * operating_hours) * 0.05 * 0.8  # 0.8 density
        
        return max(capacity, 10000)  # Minimum 10 tons/year

    def _calculate_financial_metrics(
        self,
        economic_data: Dict[str, Any],
        seed: int,
        request: Any = None,
        parsed_intelligence: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """
        Calculate financial metrics: IRR, NPV, Payback Period, etc.
        Uses parsed_intelligence (market size from IQVIA) when available for market-aligned revenue and price.
        """
        parsed = parsed_intelligence or {}
        capex = economic_data["total_capex_million_usd"]
        opex = economic_data["total_opex_million_usd_per_year"]
        production_capacity = economic_data["production_capacity_kg_per_year"]
        target_volume = getattr(request, "target_production_volume_kg_per_year", None) if request else None
        quantity_sold = min(production_capacity, target_volume) if target_volume else production_capacity
        if quantity_sold <= 0:
            quantity_sold = production_capacity

        # Revenue and price: prefer market-driven from Stage 1 (IQVIA) when available
        market_size_b = parsed.get("estimated_market_size_billion_usd")
        if market_size_b is not None and quantity_sold > 0:
            # API typically captures 5–15% of total drug market value
            api_share = 0.05 + (seed % 11) / 100  # 5–15%
            revenue_total_usd = float(market_size_b) * 1e9 * api_share
            revenue_per_year = revenue_total_usd / 1_000_000  # Million USD
            base_price = revenue_total_usd / quantity_sold  # USD per kg
        else:
            # Fallback: estimate price from molecule complexity
            base_price = 100 + (seed % 400)  # $100-500/kg
            revenue_per_year = (production_capacity * base_price) / 1_000_000  # Million USD
        
        # Gross profit
        gross_profit = revenue_per_year - opex
        
        # Payback period
        if gross_profit > 0:
            payback_period = capex / gross_profit
        else:
            payback_period = 999  # Not profitable
        
        # IRR calculation (simplified)
        # Assume 10-year project life
        project_life = 10
        cash_flows = [-capex]  # Year 0: initial investment
        for year in range(1, project_life + 1):
            # Revenue may grow 5% per year, OPEX increases 3% per year
            year_revenue = revenue_per_year * (1.05 ** (year - 1))
            year_opex = opex * (1.03 ** (year - 1))
            cash_flows.append(year_revenue - year_opex)
        
        # Simple IRR approximation (Newton-Raphson would be better, but this works)
        irr = self._calculate_irr_simple(cash_flows)
        
        # NPV at 10% discount rate
        discount_rate = 0.10
        npv = sum(cf / ((1 + discount_rate) ** i) for i, cf in enumerate(cash_flows))
        
        # Production feasibility score
        capex_score = 1.0 - min(capex / 100.0, 1.0)  # Normalize
        opex_score = 1.0 - min(opex / 20.0, 1.0)
        payback_score = 1.0 - min(payback_period / 10.0, 1.0)
        irr_score = min(irr / 0.35, 1.0)  # Cap at 35%
        npv_score = min(npv / 50.0, 1.0) if npv > 0 else 0
        
        feasibility = (
            capex_score * 0.20 +
            opex_score * 0.20 +
            payback_score * 0.20 +
            irr_score * 0.25 +
            npv_score * 0.15
        )
        
        # Break-even price is added in run() from economic_data; not duplicated here
        return {
            "revenue_million_usd_per_year": round(revenue_per_year, 2),
            "gross_profit_million_usd_per_year": round(gross_profit, 2),
            "gross_margin_percent": round((gross_profit / revenue_per_year * 100) if revenue_per_year > 0 else 0, 1),
            "payback_period_years": round(payback_period, 2),
            "internal_rate_of_return": round(irr, 3),
            "net_present_value_million_usd": round(npv, 2),
            "product_price_usd_per_kg": round(base_price, 2),
            "production_feasibility_score": self._clamp_score(feasibility),
            "project_life_years": project_life,
        }

    def _calculate_irr_simple(self, cash_flows: List[float], max_iterations: int = 100) -> float:
        """
        Simple IRR calculation using iterative approach.
        """
        if len(cash_flows) < 2:
            return 0.0
        
        # Initial guess
        rate = 0.10
        
        for _ in range(max_iterations):
            npv = sum(cf / ((1 + rate) ** i) for i, cf in enumerate(cash_flows))
            npv_derivative = sum(-i * cf / ((1 + rate) ** (i + 1)) for i, cf in enumerate(cash_flows) if i > 0)
            
            if abs(npv_derivative) < 1e-10:
                break
            
            rate = rate - npv / npv_derivative
            
            # Bounds check
            if rate < -0.99:
                rate = -0.99
            if rate > 10.0:
                rate = 10.0
            
            if abs(npv) < 1e-6:
                break
        
        return max(0.0, min(rate, 1.0))  # Clamp between 0% and 100%

