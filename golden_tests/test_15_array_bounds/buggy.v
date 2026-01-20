module memory(
    input [2:0] addr,
    input [7:0] data_in,
    input we,
    output [7:0] data_out
);
    reg [7:0] mem [0:7];           // 8 locations (0-7)
    
    assign data_out = mem[addr + 1];  // ERROR: addr=7 causes index=8 (out of bounds)
    
    always @(*) begin
        if (we)
            mem[addr + 1] = data_in;  // ERROR: Same issue
    end
endmodule
