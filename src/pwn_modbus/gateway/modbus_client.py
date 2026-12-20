"""Gateway-side Modbus client: poll a device and decode its registers into clean units.

This is the "ICS" translation layer. The HMI never speaks Modbus; it speaks JSON to the
gateway, and the gateway speaks Modbus to each PLC. Decoding reuses the exact same
register maps and codec the PLCs use, so scale factors etc. stay consistent.

``DeviceLink`` is generic over a register module, so the same code drives both the solar
inverter and the heat pump.
"""

from __future__ import annotations

import logging
from types import ModuleType

from pymodbus.client import AsyncModbusTcpClient

from ..evcharger import registers as evse_reg
from ..heatpump import registers as hp
from ..meter import registers as meter_reg
from ..mvhr import registers as mvhr_reg
from ..sunspec import registers as reg
from ..sunspec.store import RegisterStore
from ..ups import registers as ups_reg
from ..vfd import registers as vfd_reg

log = logging.getLogger("pwn_modbus.gateway")

_MAX_PER_READ = 100  # Modbus caps a single read at 125 registers; stay well under.


class DeviceLink:
    def __init__(self, host: str, port: int, unit: int, regmod: ModuleType) -> None:
        self.host, self.port, self.unit, self.reg = host, port, unit, regmod
        self._client: AsyncModbusTcpClient | None = None

    async def _ensure(self) -> AsyncModbusTcpClient:
        if self._client is None or not self._client.connected:
            self._client = AsyncModbusTcpClient(self.host, port=self.port)
            await self._client.connect()
        return self._client

    async def read_store(self) -> RegisterStore:
        """Read the whole register map into a fresh store for decoding."""
        client = await self._ensure()
        store = RegisterStore(self.reg)
        addr = 0
        while addr < self.reg.TOTAL_REGS:
            count = min(_MAX_PER_READ, self.reg.TOTAL_REGS - addr)
            rr = await client.read_holding_registers(addr, count=count, slave=self.unit)
            if rr.isError():
                raise OSError(f"Modbus read error at {addr}: {rr}")
            store.write(addr, list(rr.registers))
            addr += count
        return store

    async def write_scaled(self, name: str, value: float) -> None:
        """Write an engineering value to a point, encoding via its scale factor."""
        store = await self.read_store()  # need current scale factors to encode
        store.set_scaled(name, value)
        p = self.reg.POINTS[name]
        await self._write_raw(p.offset, store.read(p.offset, p.width))

    async def write_raw(self, name: str, value: int) -> None:
        p = self.reg.POINTS[name]
        tmp = RegisterStore(self.reg)
        tmp.set_point(name, value)
        await self._write_raw(p.offset, tmp.read(p.offset, p.width))

    async def _write_raw(self, offset: int, words: list[int]) -> None:
        client = await self._ensure()
        if len(words) == 1:
            rr = await client.write_register(offset, words[0], slave=self.unit)
        else:
            rr = await client.write_registers(offset, words, slave=self.unit)
        if rr.isError():
            raise OSError(f"Modbus write error at {offset}: {rr}")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()


def decode_solar(store: RegisterStore) -> dict:
    """Project the SunSpec solar store into the HMI's flat telemetry view."""
    state = store.get_point("I_St")
    return {
        "manufacturer": store.get_string("C_Mn"),
        "model": store.get_string("C_Md"),
        "serial": store.get_string("C_SN"),
        "firmware": store.get_string("C_Vr"),
        "ac_power_w": round(store.get_scaled("I_W"), 1),
        "pv_dc_w": round(store.get_scaled("I_DCW"), 1),
        "load_w": round(store.get_scaled("Me_W"), 1),
        "exported_w": round(store.get_scaled("Me_Exported"), 1),
        "voltage_v": round(store.get_scaled("I_PhVphA"), 1),
        "freq_hz": round(store.get_scaled("I_Hz"), 2),
        "temp_c": round(store.get_scaled("I_TmpCab"), 1),
        "energy_wh": store.get_point("I_WH"),
        "state": state,
        "state_name": reg.ST_NAMES.get(state, f"? ({state})"),
        "connected": store.get_point("Ctl_Conn") == 1,
        "power_limit_enabled": store.get_point("Ctl_WMaxLim_Ena") == 1,
        "power_limit_pct": round(store.get_scaled("Ctl_WMaxLimPct"), 1),
        "trip_vmax_v": round(store.get_scaled("Set_VMax"), 1),
        "trip_vmin_v": round(store.get_scaled("Set_VMin"), 1),
        "trip_hzmax_hz": round(store.get_scaled("Set_HzMax"), 2),
        "max_power_w": round(store.get_scaled("Set_WMax"), 0),
    }


# Kept for backwards compatibility with earlier imports/tests.
decode_telemetry = decode_solar


def decode_heatpump(store: RegisterStore) -> dict:
    """Project the heat-pump store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    comp = store.get_point("CompState")
    mode = store.get_point("OpModeActual")
    sg = store.get_point("SGState")
    risks = [name for bit, name in hp.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "outdoor_c": round(store.get_scaled("T_outdoor"), 1),
        "flow_c": round(store.get_scaled("T_flow"), 1),
        "return_c": round(store.get_scaled("T_return"), 1),
        "dhw_c": round(store.get_scaled("T_dhw"), 1),
        "room_c": round(store.get_scaled("T_room"), 1),
        "elec_w": round(store.get_scaled("P_elec"), 0),
        "thermal_w": round(store.get_scaled("P_therm"), 0),
        "cop": round(store.get_scaled("COP"), 2),
        "compressor": comp,
        "compressor_name": hp.CS_NAMES.get(comp, f"? ({comp})"),
        "compressor_speed": store.get_point("CompSpeed"),
        "mode": mode,
        "mode_name": hp.OM_NAMES.get(mode, f"? ({mode})"),
        "sg_state": sg,
        "sg_state_name": hp.SG_NAMES.get(sg, f"? ({sg})"),
        "on": store.get_point("OnOff") == 1,
        "target_room_c": round(store.get_scaled("Set_Room"), 1),
        "target_flow_c": round(store.get_scaled("Set_Flow"), 1),
        "dhw_setpoint_c": round(store.get_scaled("Set_DHW"), 1),
        "frost_enabled": store.get_point("Frost_Ena") == 1,
        "legionella_enabled": store.get_point("Legion_Ena") == 1,
        "min_cycle_s": store.get_point("MinCycle_s"),
        "risks": risks,
    }


def decode_meter(store: RegisterStore) -> dict:
    """Project the energy-meter store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    p_total = store.get_scaled("P_total")  # + import, - export
    ct = store.get_scaled("CT_Ratio")
    risks = [name for bit, name in meter_reg.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "voltage_v": round(store.get_scaled("V_L1"), 1),
        "freq_hz": round(store.get_scaled("Freq"), 2),
        "p_total_w": round(p_total, 1),
        "import_w": round(max(0.0, p_total), 1),
        "export_w": round(max(0.0, -p_total), 1),
        "power_factor": round(store.get_scaled("PF"), 3),
        "e_import_wh": store.get_point("E_import"),
        "e_export_wh": store.get_point("E_export"),
        "ct_ratio": round(ct, 3),
        "offset_w": round(store.get_scaled("P_Offset"), 1),
        "risks": risks,
    }


def decode_mvhr(store: RegisterStore) -> dict:
    """Project the MVHR store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    mode = store.get_point("Mode")
    risks = [name for bit, name in mvhr_reg.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "co2_ppm": store.get_point("CO2"),
        "humidity_pct": store.get_point("RH"),
        "outdoor_c": round(store.get_scaled("T_outdoor"), 1),
        "supply_c": round(store.get_scaled("T_supply"), 1),
        "extract_c": round(store.get_scaled("T_extract"), 1),
        "exhaust_c": round(store.get_scaled("T_exhaust"), 1),
        "heat_recovery_pct": store.get_point("HeatRecov"),
        "fan_supply_rpm": store.get_point("FanSupply"),
        "fan_extract_rpm": store.get_point("FanExtract"),
        "elec_w": store.get_point("P_elec"),
        "bypass_active": store.get_point("BypassActive") == 1,
        "filter_remain_pct": store.get_point("FilterRemain"),
        "on": store.get_point("OnOff") == 1,
        "mode": mode,
        "mode_name": mvhr_reg.VM_NAMES.get(mode, f"? ({mode})"),
        "fan_level": store.get_point("FanLevel"),
        "co2_setpoint_ppm": store.get_point("Set_CO2"),
        "bypass_enabled": store.get_point("Bypass_Ena") == 1,
        "frost_enabled": store.get_point("Frost_Ena") == 1,
        "risks": risks,
    }


def decode_vfd(store: RegisterStore) -> dict:
    """Project the VFD pump store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    rs = store.get_point("RunState")
    mode = store.get_point("Mode")
    risks = [name for bit, name in vfd_reg.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "freq_hz": round(store.get_scaled("Freq_out"), 1),
        "motor_speed_rpm": store.get_point("MotorSpeed"),
        "current_a": round(store.get_scaled("MotorCurrent"), 1),
        "elec_w": store.get_point("P_elec"),
        "pressure_bar": round(store.get_scaled("Pressure"), 2),
        "flow_lpm": round(store.get_scaled("Flow"), 1),
        "motor_temp_c": round(store.get_scaled("MotorTemp"), 1),
        "run_state": rs,
        "run_state_name": vfd_reg.RS_NAMES.get(rs, f"? ({rs})"),
        "running": store.get_point("RunStop") == 1,
        "mode": mode,
        "mode_name": vfd_reg.PM_NAMES.get(mode, f"? ({mode})"),
        "freq_setpoint_hz": round(store.get_scaled("Freq_Set"), 1),
        "pressure_setpoint_bar": round(store.get_scaled("Pressure_Set"), 2),
        "freq_max_hz": round(store.get_scaled("Freq_Max"), 1),
        "min_run_s": store.get_point("MinRun_s"),
        "risks": risks,
    }


def decode_ups(store: RegisterStore) -> dict:
    """Project the UPS store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    status = store.get_point("Status")
    risks = [name for bit, name in ups_reg.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "input_v": store.get_point("InputV"),
        "output_v": store.get_point("OutputV"),
        "freq_hz": round(store.get_scaled("Freq"), 1),
        "load_pct": store.get_point("Load"),
        "battery_pct": store.get_point("BattCharge"),
        "battery_v": round(store.get_scaled("BattV"), 1),
        "runtime_min": store.get_point("Runtime"),
        "battery_temp_c": round(store.get_scaled("BattTemp"), 1),
        "status": status,
        "status_name": ups_reg.US_NAMES.get(status, f"? ({status})"),
        "on_battery": status == ups_reg.US_ON_BATTERY,
        "output_enabled": store.get_point("Output_Ena") == 1,
        "alarm_enabled": store.get_point("Alarm_Ena") == 1,
        "charger_enabled": store.get_point("Charger_Ena") == 1,
        "self_test": store.get_point("SelfTest") == 1,
        "low_batt_threshold_pct": store.get_point("LowBatt_Thr"),
        "risks": risks,
    }


def decode_evcharger(store: RegisterStore) -> dict:
    """Project the EV-charger store into the HMI's flat telemetry view."""
    evt = store.get_point("Evt")
    st = store.get_point("State")
    risks = [name for bit, name in evse_reg.EVT_NAMES.items() if evt & bit]
    return {
        "manufacturer": store.get_string("Mn"),
        "model": store.get_string("Md"),
        "serial": store.get_string("SN"),
        "firmware": store.get_string("Vr"),
        "voltage_v": store.get_point("V_ac"),
        "current_a": round(store.get_scaled("Current"), 1),
        "power_w": store.get_point("Power"),
        "phases": store.get_point("Phases"),
        "session_wh": store.get_point("Energy_Wh"),
        "total_wh": store.get_point("Energy_Total"),
        "soc_pct": store.get_point("SoC"),
        "temp_c": round(store.get_scaled("Temp"), 1),
        "state": st,
        "state_name": evse_reg.ES_NAMES.get(st, f"? ({st})"),
        "charging": st == evse_reg.ES_CHARGING,
        "enabled": store.get_point("ChargeEnable") == 1,
        "current_limit_a": round(store.get_scaled("Cur_Set"), 1),
        "hw_max_a": round(store.get_scaled("Cur_HwMax"), 1),
        "phase_mode": store.get_point("PhaseMode"),
        "dlm_enabled": store.get_point("DLM_Ena") == 1,
        "risks": risks,
    }
